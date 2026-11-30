"use client";

import { useCallback, useEffect, useId, useState } from "react";

import { ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";

import { useStaffData } from "../hooks";
import type { ItemLookup, StockItemRef, StockLocation } from "./types";

export const KIND_LABEL: Record<string, string> = {
  receipt: "Receipt (stock in)",
  sale_retail: "Retail sale",
  sale_bulk: "Bulk sale",
  return: "Customer return",
  damage: "Damage / write-off",
  adjustment: "Adjustment (+/-)",
  transfer_out: "Transfer out",
  transfer_in: "Transfer in",
  opening_count: "Count",
};
export const ADMIN_KINDS = ["receipt", "sale_retail", "return", "damage", "adjustment"] as const;
export const REASON_REQUIRED = new Set(["damage", "adjustment", "return"]);

/** A fresh idempotency key: 32 hex characters (matches ^[A-Za-z0-9_-]{8,64}$). */
export function newKey(): string {
  const bytes = new Uint8Array(16);
  crypto.getRandomValues(bytes);
  return Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
}

/**
 * One idempotency key per logical submission. The same key is reused on every retry
 * until the server confirms it was saved; then `rotate()` starts a new submission.
 */
export function useSubmissionKey() {
  const [key, setKey] = useState<string>(newKey);
  const rotate = useCallback(() => setKey(newKey()), []);
  return { key, rotate };
}

/** True when the request may or may not have reached the server (retry with the same key is safe). */
export function isUncertain(err: unknown) {
  return err instanceof ApiError && (err.status === 0 || err.status >= 500);
}

export function itemLabel(i: StockItemRef) {
  return `${i.product_name}${i.variant_name ? ` (${i.variant_name})` : ""}`;
}

export function signed(n: number) {
  return n > 0 ? `+${n}` : String(n);
}

export function useLocations(activeOnly = false) {
  const r = useStaffData<StockLocation[]>("/admin/inventory/locations");
  return { ...r, locations: (r.data ?? []).filter((l) => !activeOnly || l.is_active) };
}

export function LocationSelect({ value, onChange, locations, label = "Location", allowAll, required, className = "" }: {
  value: number | ""; onChange: (v: number | "") => void; locations: { id: number; code: string; name: string }[];
  label?: string; allowAll?: string; required?: boolean; className?: string;
}) {
  return (
    <select className={`field-input ${className}`} aria-label={label} value={value} required={required}
      onChange={(e) => onChange(e.target.value ? Number(e.target.value) : "")}>
      <option value="">{allowAll ?? "Choose a location…"}</option>
      {locations.map((l) => <option key={l.id} value={l.id}>{l.name} ({l.code})</option>)}
    </select>
  );
}

/** Debounced item search (by SKU or saree name). */
export function useItemSearch(q: string, endpoint = "/admin/inventory/items") {
  const { call } = useAuth();
  const [found, setFound] = useState<{ term: string; items: ItemLookup[] }>({ term: "", items: [] });
  const [searching, setSearching] = useState(false);
  const term = q.trim();
  useEffect(() => {
    if (term.length < 2) return;
    let alive = true;
    const t = setTimeout(() => {
      setSearching(true);
      call<ItemLookup[]>(`${endpoint}?q=${encodeURIComponent(term)}`)
        .then((r) => alive && setFound({ term, items: r }))
        .catch(() => alive && setFound({ term, items: [] }))
        .finally(() => alive && setSearching(false));
    }, 250);
    return () => {
      alive = false;
      clearTimeout(t);
    };
  }, [term, endpoint, call]);
  return { results: term.length >= 2 && found.term === term ? found.items : [], searching };
}

/** SKU text box with suggestions from the item search (native datalist: keyboard and phone friendly). */
export function SkuInput({ value, onChange, label = "SKU", className = "", invalid }: {
  value: string; onChange: (v: string) => void; label?: string; className?: string; invalid?: boolean;
}) {
  const id = useId();
  const { results } = useItemSearch(value);
  return (
    <>
      <input className={`field-input font-mono ${invalid ? "!border-rani" : ""} ${className}`} aria-label={label}
        aria-invalid={invalid || undefined} list={id} autoComplete="off" spellCheck={false}
        placeholder="SKU or saree name" value={value} onChange={(e) => onChange(e.target.value)} />
      <datalist id={id}>
        {results.map((r) => <option key={r.item.sku} value={r.item.sku}>{itemLabel(r.item)}</option>)}
      </datalist>
    </>
  );
}

/**
 * Split an API error into per-line messages (0-based line index) and the rest.
 * Understands `lines.N.field` validation errors and `{row, message}` stock errors (row is 1-based).
 */
export function lineErrors(err: unknown, listField = "lines"): { byLine: Record<number, string[]>; other: string[] } {
  const byLine: Record<number, string[]> = {};
  const other: string[] = [];
  if (!(err instanceof ApiError) || !Array.isArray(err.details)) return { byLine, other };
  const re = new RegExp(`^${listField}\\.(\\d+)`);
  for (const d of err.details as { field?: string; row?: number; message?: string }[]) {
    const msg = (d.message ?? "").replace(/^Value error, /, "");
    const m = d.field ? re.exec(d.field) : null;
    const idx = m ? Number(m[1]) : typeof d.row === "number" ? d.row - 1 : null;
    if (idx !== null) (byLine[idx] ??= []).push(msg);
    else other.push(d.field ? `${d.field.replace(/_/g, " ")}: ${msg}` : msg);
  }
  return { byLine, other };
}

/** Error summary that omits details already shown next to each line. */
export function LineErrorSummary({ error, listField = "lines" }: { error: unknown; listField?: string }) {
  if (!error) return null;
  const msg = error instanceof Error ? error.message : String(error);
  const { byLine, other } = lineErrors(error, listField);
  const lineCount = Object.keys(byLine).length;
  return (
    <div role="alert" className="rounded-md border border-rani/30 bg-[#fdf0f4] px-4 py-3 text-sm text-rani-dark">
      <p className="font-semibold">{msg}{isUncertain(error) ? " It may or may not have been saved: retry, it will not be recorded twice." : ""}</p>
      {lineCount > 0 && <p>{lineCount === 1 ? "1 line has" : `${lineCount} lines have`} a problem, marked below.</p>}
      {other.length > 0 && <ul className="mt-1 list-disc pl-5">{other.map((o, i) => <li key={i}>{o}</li>)}</ul>}
    </div>
  );
}

export function Notice({ tone = "ok", children }: { tone?: "ok" | "info"; children: React.ReactNode }) {
  return (
    <div role="status" className={`rounded-md border px-4 py-3 text-sm ${tone === "ok" ? "border-parrot/30 bg-[#e8f5ee] text-parrot" : "border-neel/30 bg-neel-soft text-neel"}`}>
      {children}
    </div>
  );
}

