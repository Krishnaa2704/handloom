"use client";

import { useState } from "react";

import { useAction, useStaffData } from "@/components/admin/hooks";
import { KIND_LABEL, isUncertain, itemLabel, signed, useItemSearch, useSubmissionKey } from "@/components/admin/stock/shared";
import type { ItemLookup, Movement, RecordResult, WorkerLocation } from "@/components/admin/stock/types";
import { Button, Empty, ErrorNote, Spinner } from "@/components/admin/ui";
import { ApiError, mediaUrl } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { dateTime } from "@/lib/format";
import type { Page } from "@/lib/types";

const KINDS = [
  ["receipt", "Received", "Stock arrived here"],
  ["sale_retail", "Sold", "Sold to a customer"],
  ["damage", "Damaged", "Damaged or lost"],
] as const;
type Kind = (typeof KINDS)[number][0];

const big = "min-h-11 text-base";

function LocationPicker({ locations, current, onChange }: { locations: WorkerLocation[]; current: number | null; onChange: (id: number) => void }) {
  const { call } = useAuth();
  const { busy, error, run } = useAction();
  return (
    <section className="rounded-lg border border-line bg-white p-4">
      <h2 className="font-sans text-base font-semibold">Where are you now?</h2>
      <div className="mt-2 grid gap-2 sm:grid-cols-2">
        {locations.map((l) => (
          <Button key={l.id} variant={current === l.id ? "primary" : "secondary"} className={`${big} justify-start`} aria-pressed={current === l.id} disabled={busy}
            onClick={() => run(async () => {
              await call("/worker/inventory/current-location", { method: "PUT", body: { location_id: l.id } });
              onChange(l.id);
            })}>
            {l.name} <span className="font-normal opacity-75">({l.code})</span>
          </Button>
        ))}
      </div>
      <div className="mt-2"><ErrorNote error={error} /></div>
    </section>
  );
}

function RecordForm({ item, location, onSaved, onClear }: { item: ItemLookup; location: WorkerLocation; onSaved: () => void; onClear: () => void }) {
  const { call } = useAuth();
  const { busy, error, setError, run } = useAction();
  const { key, rotate } = useSubmissionKey();
  const [kind, setKind] = useState<Kind>("sale_retail");
  const [qty, setQty] = useState(1);
  const [reason, setReason] = useState("");
  const [done, setDone] = useState<RecordResult | null>(null);
  const here = item.locations.find((l) => l.location_id === location.id);
  const needsReason = kind === "damage";
  const restart = () => { rotate(); setDone(null); setError(null); setQty(1); setReason(""); };

  if (done) {
    const m = done.movements[0];
    return (
      <section role="status" className="rounded-lg border-2 border-parrot bg-[#e8f5ee] p-4">
        <p className="text-lg font-semibold text-parrot">✓ Saved{done.replayed ? " (already recorded, not counted twice)" : ""}</p>
        {m && <p className="mt-1">{KIND_LABEL[m.kind] ?? m.kind}: {m.item.sku}, {signed(m.quantity)}. Now {m.balance_after} at {m.location.name}.</p>}
        <div className="mt-3 flex flex-wrap gap-2">
          <Button className={big} onClick={restart}>Record again for this saree</Button>
          <Button variant="secondary" className={big} onClick={onClear}>Find another saree</Button>
        </div>
      </section>
    );
  }
  return (
    <section className="rounded-lg border border-line bg-white p-4">
      <div className="flex items-start gap-3">
        {item.item.thumb_url && (
          // eslint-disable-next-line @next/next/no-img-element
          <img src={mediaUrl(item.item.thumb_url) ?? ""} alt="" className="h-16 w-16 rounded object-cover" />
        )}
        <div className="min-w-0 flex-1">
          <p className="font-semibold">{itemLabel(item.item)}</p>
          <p className="font-mono text-sm">{item.item.sku}</p>
          <p className="text-sm text-muted">{here ? `${here.on_hand} at ${location.name}` : `None recorded at ${location.name}`}</p>
        </div>
        <Button variant="ghost" className={big} onClick={onClear}>Change</Button>
      </div>

      <fieldset className="mt-4">
        <legend className="text-sm font-medium">What happened?</legend>
        <div className="mt-1 grid grid-cols-3 gap-2">
          {KINDS.map(([k, label, help]) => (
            <Button key={k} variant={kind === k ? "primary" : "secondary"} className={`${big} flex-col !gap-0`} aria-pressed={kind === k} onClick={() => setKind(k)}>
              {label}<span className="text-xs font-normal opacity-75">{help}</span>
            </Button>
          ))}
        </div>
      </fieldset>

      <div className="mt-4">
        <span className="text-sm font-medium" id="qty-label">How many?</span>
        <div className="mt-1 flex items-center gap-2" role="group" aria-labelledby="qty-label">
          <Button variant="secondary" className={`${big} min-w-11 text-xl`} aria-label="One fewer" disabled={qty <= 1} onClick={() => setQty(qty - 1)}>−</Button>
          <input className="field-input h-11 w-24 text-center text-lg" type="number" inputMode="numeric" min={1} max={100000} aria-labelledby="qty-label"
            value={qty} onChange={(e) => setQty(Math.max(1, Math.floor(Number(e.target.value) || 1)))} />
          <Button variant="secondary" className={`${big} min-w-11 text-xl`} aria-label="One more" onClick={() => setQty(qty + 1)}>+</Button>
        </div>
      </div>

      {needsReason && (
        <label className="mt-4 block">
          <span className="text-sm font-medium">What happened to it? (required)</span>
          <input className="field-input mt-1 h-11" required minLength={3} maxLength={300} value={reason} onChange={(e) => setReason(e.target.value)} placeholder="e.g. stain on the pallu" />
        </label>
      )}

      {error ? (
        <div role="alert" className="mt-4 rounded-lg border-2 border-rani bg-[#fdf0f4] p-3 text-rani-dark">
          <p className="text-lg font-semibold">✗ NOT saved</p>
          <p>{error instanceof Error ? error.message : String(error)}</p>
          {error instanceof ApiError && error.fieldErrors.map((d, i) => <p key={i} className="text-sm">{d.message.replace(/^Value error, /, "")}</p>)}
          {isUncertain(error) && <p className="mt-1 text-sm">Check your connection and press Try again. It will not be counted twice.</p>}
          {error instanceof ApiError && error.code === "idempotency_conflict" && (
            <p className="mt-1 text-sm">The first try may have been saved. Check &ldquo;My recent entries&rdquo; below, or <button className="font-semibold underline" onClick={restart}>start a new entry</button>.</p>
          )}
        </div>
      ) : null}

      <Button className={`${big} mt-4 w-full`} disabled={busy || (needsReason && reason.trim().length < 3)}
        onClick={() => run(async () => {
          const r = await call<RecordResult>("/worker/inventory/movements", {
            method: "POST",
            body: { kind, sku: item.item.sku, quantity: qty, location_id: location.id, reason: needsReason ? reason.trim() : null, idempotency_key: key },
          });
          setDone(r);
          onSaved();
        })}>
        {busy ? "Saving…" : error ? "Try again" : `Save: ${KINDS.find(([k]) => k === kind)?.[1]} ${qty}`}
      </Button>
    </section>
  );
}

function FindItem({ onPick, location }: { onPick: (i: ItemLookup) => void; location: WorkerLocation }) {
  const [q, setQ] = useState("");
  const { results, searching } = useItemSearch(q, "/worker/inventory/items");
  return (
    <section className="rounded-lg border border-line bg-white p-4">
      <label className="block">
        <span className="font-sans text-base font-semibold">Find the saree</span>
        <input className="field-input mt-2 h-11 text-base" type="search" autoComplete="off" spellCheck={false} placeholder="Type the SKU or name"
          value={q} onChange={(e) => setQ(e.target.value)} />
      </label>
      {searching && <p className="mt-2 text-sm text-muted">Searching…</p>}
      {q.trim().length >= 2 && !searching && results.length === 0 && <p className="mt-2 text-sm text-muted">No saree matches &ldquo;{q.trim()}&rdquo;.</p>}
      <ul className="mt-2 space-y-2">
        {results.map((r) => {
          const here = r.locations.find((l) => l.location_id === location.id);
          return (
            <li key={r.item.sku}>
              <button type="button" onClick={() => onPick(r)} className="flex min-h-11 w-full items-center gap-3 rounded-md border border-line p-2 text-left hover:border-ink/40">
                {r.item.thumb_url ? (
                  // eslint-disable-next-line @next/next/no-img-element
                  <img src={mediaUrl(r.item.thumb_url) ?? ""} alt="" className="h-12 w-12 rounded object-cover" />
                ) : <span className="h-12 w-12 rounded bg-mist" />}
                <span className="min-w-0 flex-1">
                  <span className="block font-medium">{itemLabel(r.item)}</span>
                  <span className="block font-mono text-sm">{r.item.sku}</span>
                </span>
                <span className="text-sm text-muted">{here ? `${here.on_hand} here` : "0 here"}</span>
              </button>
            </li>
          );
        })}
      </ul>
    </section>
  );
}

export default function MyStockPage() {
  const { me } = useAuth();
  const locs = useStaffData<WorkerLocation[]>(me?.is_worker ? "/worker/inventory/locations" : null);
  const recent = useStaffData<Page<Movement>>(me?.is_worker ? "/worker/inventory/movements?page_size=10" : null);
  const [chosen, setChosen] = useState<number | null>(null);
  const [item, setItem] = useState<ItemLookup | null>(null);

  if (!me?.is_worker) return <Empty title="This page is for staff with the worker role" />;
  if (locs.loading) return <Spinner />;
  const locations = locs.data ?? [];
  const currentId = chosen ?? locations.find((l) => l.is_current)?.id ?? (locations.length === 1 ? locations[0].id : null);
  const current = locations.find((l) => l.id === currentId) ?? null;
  return (
    <div className="mx-auto max-w-xl space-y-4">
      <h1 className="text-3xl">Stock</h1>
      <ErrorNote error={locs.error} />
      {locs.data && locations.length === 0 ? (
        <Empty title="You aren't assigned to a shop or warehouse yet">Ask the owner to assign you under Locations.</Empty>
      ) : (
        <>
          <LocationPicker locations={locations} current={currentId} onChange={(id) => { setChosen(id); setItem(null); }} />
          {current && (item
            ? <RecordForm key={`${item.item.sku}-${current.id}`} item={item} location={current} onSaved={recent.reload} onClear={() => setItem(null)} />
            : <FindItem location={current} onPick={setItem} />)}
        </>
      )}
      <section className="rounded-lg border border-line bg-white p-4">
        <h2 className="font-sans text-base font-semibold">My recent entries</h2>
        <ErrorNote error={recent.error} />
        {recent.loading ? <Spinner /> : recent.data && recent.data.items.length === 0 ? <p className="mt-2 text-sm text-muted">Nothing recorded yet.</p> : (
          <ul className="mt-2 divide-y divide-line text-sm">
            {recent.data?.items.map((m) => (
              <li key={m.id} className="py-2">
                <p><strong>{KIND_LABEL[m.kind] ?? m.kind}</strong> {signed(m.quantity)} <span className="font-mono">{m.item.sku}</span> at {m.location.code}</p>
                <p className="text-muted">{itemLabel(m.item)}, now {m.balance_after}. {dateTime(m.created_at)}{m.reason ? `. ${m.reason}` : ""}</p>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
