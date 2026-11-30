"use client";

import Link from "next/link";
import { useState } from "react";

import { useAction } from "@/components/admin/hooks";
import {
  ADMIN_KINDS, KIND_LABEL, LineErrorSummary, LocationSelect, Notice, REASON_REQUIRED, SkuInput, itemLabel, lineErrors,
  signed, useItemSearch, useLocations, useSubmissionKey,
} from "@/components/admin/stock/shared";
import type { RecordResult } from "@/components/admin/stock/types";
import { Button, Card, ErrorNote, Field, PageTitle, Spinner } from "@/components/admin/ui";
import { ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";

function Saved({ result, onAgain }: { result: RecordResult; onAgain: () => void }) {
  return (
    <Notice>
      <p className="font-semibold">{result.replayed ? "Already saved earlier (not recorded twice)." : "Saved."}</p>
      <ul className="mt-1">
        {result.movements.map((m) => (
          <li key={m.id}>{KIND_LABEL[m.kind] ?? m.kind}: {m.item.sku} {itemLabel(m.item)} at {m.location.code}, {signed(m.quantity)}, now {m.balance_after} on hand</li>
        ))}
      </ul>
      <Button variant="secondary" className="mt-2" onClick={onAgain}>Record another</Button>
    </Notice>
  );
}

function IdempotencyHint({ error, onNew }: { error: unknown; onNew: () => void }) {
  if (!(error instanceof ApiError) || error.code !== "idempotency_conflict") return null;
  return (
    <p className="mt-2 text-sm">
      An earlier attempt with this form may already be saved. Check <Link className="text-neel underline" href="/admin/stock/movements">movements</Link>{" "}
      before continuing, or <button className="font-semibold text-neel underline" onClick={onNew}>start a new entry</button>.
    </p>
  );
}

function SingleMovement() {
  const { call } = useAuth();
  const { locations, loading } = useLocations(true);
  const { busy, error, setError, run } = useAction();
  const { key, rotate } = useSubmissionKey();
  const [kind, setKind] = useState<string>("receipt");
  const [sku, setSku] = useState("");
  const [qty, setQty] = useState("1");
  const [location, setLocation] = useState<number | "">("");
  const [reason, setReason] = useState("");
  const [reference, setReference] = useState("");
  const [result, setResult] = useState<RecordResult | null>(null);
  const { results } = useItemSearch(sku);
  const match = results.find((r) => r.item.sku.toUpperCase() === sku.trim().toUpperCase());
  const here = match?.locations.find((l) => l.location_id === location);

  const reset = () => {
    rotate();
    setResult(null);
    setError(null);
    setSku("");
    setQty("1");
    setReason("");
    setReference("");
  };
  if (loading) return <Spinner />;
  if (result) return <Saved result={result} onAgain={reset} />;
  const fields = error instanceof ApiError ? Object.fromEntries(error.fieldErrors.map((d) => [d.field, d.message.replace(/^Value error, /, "")])) : {};
  return (
    <form className="grid gap-4 sm:grid-cols-2" onSubmit={(e) => {
      e.preventDefault();
      void run(async () => {
        const r = await call<RecordResult>("/admin/inventory/movements", {
          method: "POST",
          body: { kind, sku: sku.trim(), quantity: Number(qty), location_id: location, reason: reason || null, reference: reference || null, idempotency_key: key },
        });
        setResult(r);
      });
    }}>
      <Field label="What happened" error={fields.kind}>
        <select className="field-input" value={kind} onChange={(e) => setKind(e.target.value)}>
          {ADMIN_KINDS.map((k) => <option key={k} value={k}>{KIND_LABEL[k]}</option>)}
        </select>
      </Field>
      <Field label="Location" error={fields.location_id}>
        <LocationSelect value={location} onChange={setLocation} locations={locations} required />
      </Field>
      <Field label="SKU" error={fields.sku} hint={match ? `${itemLabel(match.item)}${location ? `: ${here?.on_hand ?? 0} on hand here` : ""}` : "Type to see suggestions"}>
        <SkuInput value={sku} onChange={setSku} invalid={!!fields.sku} />
      </Field>
      <Field label={kind === "adjustment" ? "Change (+ adds, - removes)" : "Quantity"} error={fields.quantity}>
        <input className="field-input" type="number" required step={1} min={kind === "adjustment" ? -100000 : 1} max={100000}
          value={qty} onChange={(e) => setQty(e.target.value)} />
      </Field>
      <Field label={`Reason${REASON_REQUIRED.has(kind) ? " (required)" : " (optional)"}`} error={fields.reason}>
        <input className="field-input" maxLength={300} required={REASON_REQUIRED.has(kind)} minLength={REASON_REQUIRED.has(kind) ? 3 : undefined}
          value={reason} onChange={(e) => setReason(e.target.value)} placeholder={kind === "damage" ? "e.g. water damage in storage" : ""} />
      </Field>
      <Field label="Reference (optional)" error={fields.reference} hint="Invoice, bill or supplier note number">
        <input className="field-input" maxLength={100} value={reference} onChange={(e) => setReference(e.target.value)} />
      </Field>
      <div className="sm:col-span-2">
        <ErrorNote error={error} />
        <IdempotencyHint error={error} onNew={reset} />
        <Button type="submit" className="mt-2" disabled={busy || !location || !sku.trim()}>
          {busy ? "Saving…" : error ? "Retry" : "Save movement"}
        </Button>
      </div>
    </form>
  );
}

type SaleLine = { sku: string; quantity: string };

function BulkSale() {
  const { call } = useAuth();
  const { locations, loading } = useLocations(true);
  const { busy, error, setError, run } = useAction();
  const { key, rotate } = useSubmissionKey();
  const [location, setLocation] = useState<number | "">("");
  const [reference, setReference] = useState("");
  const [note, setNote] = useState("");
  const [lines, setLines] = useState<SaleLine[]>([{ sku: "", quantity: "1" }]);
  const [result, setResult] = useState<RecordResult | null>(null);
  const setLine = (i: number, patch: Partial<SaleLine>) => setLines(lines.map((l, n) => (n === i ? { ...l, ...patch } : l)));
  const { byLine } = lineErrors(error);
  const units = lines.reduce((s, l) => s + (Number(l.quantity) || 0), 0);

  const reset = () => {
    rotate();
    setResult(null);
    setError(null);
    setLines([{ sku: "", quantity: "1" }]);
    setReference("");
    setNote("");
  };
  if (loading) return <Spinner />;
  if (result) return <Saved result={result} onAgain={reset} />;
  return (
    <form className="space-y-4" onSubmit={(e) => {
      e.preventDefault();
      if (!confirm(`Record a bulk sale of ${lines.length} line(s), ${units} unit(s)? Stock goes down at once.`)) return;
      void run(async () => {
        const r = await call<RecordResult>("/admin/inventory/bulk-sale", {
          method: "POST",
          body: { location_id: location, reference: reference.trim(), note: note || null, idempotency_key: key,
            lines: lines.map((l) => ({ sku: l.sku.trim(), quantity: Number(l.quantity) })) },
        });
        setResult(r);
      });
    }}>
      <div className="grid gap-4 sm:grid-cols-3">
        <Field label="Sold from"><LocationSelect value={location} onChange={setLocation} locations={locations} label="Sold from" required /></Field>
        <Field label="Reference (required)" hint="Invoice, order or enquiry number">
          <input className="field-input" required maxLength={100} value={reference} onChange={(e) => setReference(e.target.value)} />
        </Field>
        <Field label="Note (optional)"><input className="field-input" maxLength={300} value={note} onChange={(e) => setNote(e.target.value)} /></Field>
      </div>
      <div className="space-y-2">
        <p className="text-sm font-medium">Lines</p>
        {lines.map((l, i) => (
          <div key={i}>
            <div className="grid grid-cols-[1fr_110px_auto] gap-2">
              <SkuInput value={l.sku} onChange={(v) => setLine(i, { sku: v })} label={`Line ${i + 1} SKU`} invalid={!!byLine[i]} />
              <input className="field-input" type="number" min={1} max={100000} required aria-label={`Line ${i + 1} quantity`}
                value={l.quantity} onChange={(e) => setLine(i, { quantity: e.target.value })} />
              <Button variant="ghost" aria-label={`Remove line ${i + 1}`} disabled={lines.length === 1}
                onClick={() => setLines(lines.filter((_, n) => n !== i))}>Remove</Button>
            </div>
            {byLine[i]?.map((m, n) => <p key={n} className="mt-0.5 text-xs font-medium text-rani">Line {i + 1}: {m}</p>)}
          </div>
        ))}
        <Button variant="secondary" disabled={lines.length >= 200} onClick={() => setLines([...lines, { sku: "", quantity: "1" }])}>Add line</Button>
      </div>
      <LineErrorSummary error={error} />
      <IdempotencyHint error={error} onNew={reset} />
      <Button type="submit" disabled={busy || !location || !reference.trim() || lines.some((l) => !l.sku.trim())}>
        {busy ? "Saving…" : error ? "Retry bulk sale" : `Record bulk sale (${units} units)`}
      </Button>
    </form>
  );
}

export default function RecordPage() {
  const [tab, setTab] = useState<"single" | "bulk">("single");
  return (
    <>
      <PageTitle title="Record stock movement">
        <Link href="/admin/stock" className="text-sm text-neel underline">Back to stock</Link>
      </PageTitle>
      <div role="tablist" className="mb-4 flex gap-2">
        {([["single", "Single movement"], ["bulk", "Bulk sale (many lines)"]] as const).map(([t, label]) => (
          <Button key={t} role="tab" aria-selected={tab === t} variant={tab === t ? "primary" : "secondary"} onClick={() => setTab(t)}>{label}</Button>
        ))}
      </div>
      <Card>{tab === "single" ? <SingleMovement /> : <BulkSale />}</Card>
    </>
  );
}
