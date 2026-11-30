"use client";

import { useState } from "react";

import { useAction, useStaffData } from "@/components/admin/hooks";
import {
  LineErrorSummary, LocationSelect, SkuInput, itemLabel, lineErrors, useLocations, useSubmissionKey,
} from "@/components/admin/stock/shared";
import type { Transfer, TransferStatus } from "@/components/admin/stock/types";
import { Button, Card, Empty, ErrorNote, Field, PageTitle, Pager, Spinner, StatusBadge } from "@/components/admin/ui";
import { qs } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { dateTime } from "@/lib/format";
import type { Page } from "@/lib/types";

const STATUSES: [TransferStatus | "", string][] = [["", "All"], ["draft", "Draft"], ["dispatched", "In transit"], ["received", "Received"], ["cancelled", "Cancelled"]];
const TONE: Record<TransferStatus, string> = { draft: "draft", dispatched: "running", received: "succeeded", cancelled: "cancelled" };

type Line = { sku: string; quantity: string };

function NewTransfer({ onCreated, onCancel }: { onCreated: () => void; onCancel: () => void }) {
  const { call } = useAuth();
  const { locations } = useLocations(true);
  const { busy, error, run } = useAction();
  const { key } = useSubmissionKey();
  const [from, setFrom] = useState<number | "">("");
  const [to, setTo] = useState<number | "">("");
  const [note, setNote] = useState("");
  const [lines, setLines] = useState<Line[]>([{ sku: "", quantity: "1" }]);
  const setLine = (i: number, p: Partial<Line>) => setLines(lines.map((l, n) => (n === i ? { ...l, ...p } : l)));
  const { byLine } = lineErrors(error, "items");
  return (
    <Card title="New transfer (saved as draft)">
      <form className="space-y-4" onSubmit={(e) => {
        e.preventDefault();
        void run(async () => {
          await call<Transfer>("/admin/inventory/transfers", {
            method: "POST",
            body: { from_location_id: from, to_location_id: to, note: note.trim() || null, idempotency_key: key,
              items: lines.map((l) => ({ sku: l.sku.trim(), quantity: Number(l.quantity) })) },
          });
          onCreated();
        });
      }}>
        <div className="grid gap-4 sm:grid-cols-3">
          <Field label="From"><LocationSelect value={from} onChange={setFrom} locations={locations} label="From" required /></Field>
          <Field label="To"><LocationSelect value={to} onChange={setTo} locations={locations.filter((l) => l.id !== from)} label="To" required /></Field>
          <Field label="Note (optional)"><input className="field-input" maxLength={500} value={note} onChange={(e) => setNote(e.target.value)} /></Field>
        </div>
        {lines.map((l, i) => (
          <div key={i}>
            <div className="grid grid-cols-[1fr_110px_auto] gap-2">
              <SkuInput value={l.sku} onChange={(v) => setLine(i, { sku: v })} label={`Line ${i + 1} SKU`} invalid={!!byLine[i]} />
              <input className="field-input" type="number" min={1} max={100000} required aria-label={`Line ${i + 1} quantity`}
                value={l.quantity} onChange={(e) => setLine(i, { quantity: e.target.value })} />
              <Button variant="ghost" disabled={lines.length === 1} onClick={() => setLines(lines.filter((_, n) => n !== i))}>Remove</Button>
            </div>
            {byLine[i]?.map((m, n) => <p key={n} className="mt-0.5 text-xs font-medium text-rani">Line {i + 1}: {m}</p>)}
          </div>
        ))}
        <Button variant="secondary" onClick={() => setLines([...lines, { sku: "", quantity: "1" }])}>Add line</Button>
        <LineErrorSummary error={error} listField="items" />
        <div className="flex gap-2">
          <Button type="submit" disabled={busy || !from || !to || lines.some((l) => !l.sku.trim())}>{busy ? "Saving…" : "Save draft"}</Button>
          <Button variant="ghost" onClick={onCancel}>Cancel</Button>
        </div>
      </form>
    </Card>
  );
}

const ACTIONS = {
  dispatch: { label: "Dispatch", ask: (t: Transfer) => `Dispatch ${t.reference}? ${t.total_units} unit(s) leave ${t.from_location.name} now and show as in transit.` },
  receive: { label: "Mark received", ask: (t: Transfer) => `Mark ${t.reference} received at ${t.to_location.name}? ${t.total_units} unit(s) are added there.` },
  cancel: { label: "Cancel draft", ask: (t: Transfer) => `Cancel draft ${t.reference}? This can't be undone.` },
} as const;

function TransferCard({ t, onChanged }: { t: Transfer; onChanged: () => void }) {
  const { call } = useAuth();
  const { busy, error, run } = useAction();
  const actions = t.status === "draft" ? (["dispatch", "cancel"] as const) : t.status === "dispatched" ? (["receive"] as const) : [];
  return (
    <article className="rounded-lg border border-line bg-white p-4">
      <header className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <p className="font-semibold"><span className="font-mono">{t.reference}</span>: {t.from_location.name} → {t.to_location.name}</p>
          <p className="text-sm text-muted">
            {t.total_units} unit(s). Created {dateTime(t.created_at)}{t.created_by ? ` by ${t.created_by.full_name}` : ""}
            {t.dispatched_at && `; dispatched ${dateTime(t.dispatched_at)}${t.dispatched_by ? ` by ${t.dispatched_by.full_name}` : ""}`}
            {t.received_at && `; received ${dateTime(t.received_at)}${t.received_by ? ` by ${t.received_by.full_name}` : ""}`}
            {t.cancelled_at && `; cancelled ${dateTime(t.cancelled_at)}${t.cancelled_by ? ` by ${t.cancelled_by.full_name}` : ""}`}
          </p>
        </div>
        <StatusBadge status={TONE[t.status]} label={STATUSES.find(([s]) => s === t.status)?.[1]} />
      </header>
      {t.note && <p className="mt-2 rounded bg-mist p-2 text-sm">{t.note}</p>}
      <ul className="mt-2 text-sm">
        {t.items.map((i) => <li key={i.id}><span className="font-mono">{i.item.sku}</span> {itemLabel(i.item)} × <strong>{i.quantity}</strong></li>)}
      </ul>
      {actions.length > 0 && (
        <div className="mt-3 flex gap-2">
          {actions.map((a) => (
            <Button key={a} variant={a === "cancel" ? "danger" : "primary"} disabled={busy}
              onClick={() => confirm(ACTIONS[a].ask(t)) && run(async () => {
                await call(`/admin/inventory/transfers/${t.id}/${a}`, { method: "POST" });
                onChanged();
              })}>
              {ACTIONS[a].label}
            </Button>
          ))}
        </div>
      )}
      <div className="mt-2"><ErrorNote error={error} /></div>
    </article>
  );
}

export default function TransfersPage() {
  const [status, setStatus] = useState<TransferStatus | "">("");
  const [page, setPage] = useState(1);
  const [creating, setCreating] = useState(false);
  const { data, error, loading, reload } = useStaffData<Page<Transfer>>(`/admin/inventory/transfers${qs({ status, page })}`);
  return (
    <>
      <PageTitle title="Transfers">
        {!creating && <Button onClick={() => setCreating(true)}>New transfer</Button>}
      </PageTitle>
      {creating && <div className="mb-6"><NewTransfer onCreated={() => { setCreating(false); setStatus("draft"); setPage(1); reload(); }} onCancel={() => setCreating(false)} /></div>}
      <div className="mb-4 flex flex-wrap gap-2" role="tablist" aria-label="Transfer status">
        {STATUSES.map(([s, label]) => (
          <Button key={s} role="tab" aria-selected={status === s} variant={status === s ? "primary" : "secondary"}
            onClick={() => { setStatus(s); setPage(1); }}>{label}</Button>
        ))}
      </div>
      <ErrorNote error={error} />
      {loading ? <Spinner /> : data && data.items.length === 0 ? <Empty title="No transfers here" /> : data && (
        <div className="space-y-3">
          {data.items.map((t) => <TransferCard key={`${t.id}-${t.status}`} t={t} onChanged={reload} />)}
          <Pager page={data.page} pages={data.pages} onPage={setPage} />
        </div>
      )}
    </>
  );
}
