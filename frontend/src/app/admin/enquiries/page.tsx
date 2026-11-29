"use client";

import Link from "next/link";
import { useState } from "react";

import { useAction, useStaffData } from "@/components/admin/hooks";
import { Button, Empty, ErrorNote, PageTitle, Pager, Spinner, StatusBadge } from "@/components/admin/ui";
import { qs } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { dateTime } from "@/lib/format";
import type { Enquiry, Page } from "@/lib/types";

function EnquiryRow({ e, onSaved }: { e: Enquiry; onSaved: () => void }) {
  const { call } = useAuth();
  const { busy, error, run } = useAction();
  const [status, setStatus] = useState(e.status);
  const [notes, setNotes] = useState(e.staff_notes ?? "");
  return (
    <article className="rounded-lg border border-line bg-white p-4">
      <header className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <p className="font-semibold">{e.name ?? (e.channel === "whatsapp" ? "WhatsApp visitor" : "Anonymous")} <span className="font-normal text-muted">ENQ-{e.id}</span></p>
          <p className="text-sm text-muted">
            {[e.email && <a key="e" className="underline" href={`mailto:${e.email}`}>{e.email}</a>, e.phone, e.city].filter(Boolean).map((x, i) => <span key={i}>{i > 0 && ", "}{x}</span>)}
          </p>
        </div>
        <div className="flex items-center gap-2 text-sm">
          <StatusBadge status={e.channel} label={e.channel === "whatsapp" ? "WhatsApp" : "Form"} />
          <StatusBadge status={e.status} />
          <span className="text-muted">{dateTime(e.created_at)}</span>
        </div>
      </header>
      {e.message && <p className="mt-3 whitespace-pre-line rounded bg-mist p-3 text-sm">{e.message}</p>}
      {e.items.length > 0 && (
        <ul className="mt-3 space-y-1 text-sm">
          {e.items.map((i, n) => (
            <li key={n}>
              {i.product_id ? <Link className="font-medium text-neel underline" href={`/admin/products/${i.product_id}`}>{i.product_name}</Link> : i.product_name}
              {i.variant_name && ` (${i.variant_name})`} <span className="text-muted">{i.product_sku}, {i.price_at_enquiry} when asked</span>
            </li>
          ))}
        </ul>
      )}
      {e.channel === "whatsapp" && !e.phone && (
        <p className="mt-2 text-xs text-muted">WhatsApp leads are recorded when the visitor opens the chat. Match the reference ENQ-{e.id} in your WhatsApp messages.</p>
      )}
      <div className="mt-3 grid gap-2 sm:grid-cols-[160px_1fr_auto]">
        <select className="field-input" value={status} onChange={(ev) => setStatus(ev.target.value as Enquiry["status"])} aria-label="Status">
          <option value="new">New</option><option value="contacted">Contacted</option><option value="closed">Closed</option>
        </select>
        <input className="field-input" placeholder="Notes for the team" value={notes} onChange={(ev) => setNotes(ev.target.value)} aria-label="Notes" />
        <Button disabled={busy} onClick={() => run(async () => { await call(`/admin/enquiries/${e.id}`, { method: "PATCH", body: { status, staff_notes: notes } }); onSaved(); })}>
          {busy ? "Saving…" : "Save"}
        </Button>
      </div>
      {e.handled_by && <p className="mt-1 text-xs text-muted">Last handled by {e.handled_by.full_name}</p>}
      <ErrorNote error={error} />
    </article>
  );
}

export default function EnquiriesPage() {
  const [status, setStatus] = useState("");
  const [page, setPage] = useState(1);
  const { data, error, loading, reload } = useStaffData<Page<Enquiry>>(`/admin/enquiries${qs({ status, page })}`);
  return (
    <>
      <PageTitle title="Enquiries">
        <select className="field-input w-auto" value={status} onChange={(e) => { setStatus(e.target.value); setPage(1); }} aria-label="Filter">
          <option value="">All</option><option value="new">New</option><option value="contacted">Contacted</option><option value="closed">Closed</option>
        </select>
      </PageTitle>
      <ErrorNote error={error} />
      {loading ? <Spinner /> : data && data.items.length === 0 ? <Empty title="No enquiries yet" /> : data && (
        <div className="space-y-3">
          {data.items.map((e) => <EnquiryRow key={`${e.id}-${e.updated_at}`} e={e} onSaved={reload} />)}
          <Pager page={data.page} pages={data.pages} onPage={setPage} />
        </div>
      )}
    </>
  );
}
