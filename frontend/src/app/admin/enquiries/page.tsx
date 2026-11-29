"use client";

import Link from "next/link";
import { useState } from "react";

import { useAction, useStaffData } from "@/components/admin/hooks";
import { Button, Empty, ErrorNote, PageTitle, Pager, Spinner, StatusBadge } from "@/components/admin/ui";
import { qs } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { dateTime, statusLabel } from "@/lib/format";
import { ENQUIRY_STATUSES, type Enquiry, type Page } from "@/lib/types";

const label = (s: string) => statusLabel[s] ?? s.charAt(0).toUpperCase() + s.slice(1);

function EnquiryRow({ e, onSaved }: { e: Enquiry; onSaved: () => void }) {
  const { call } = useAuth();
  const { busy, error, run } = useAction();
  const [status, setStatus] = useState(e.status);
  const [notes, setNotes] = useState(e.staff_notes ?? "");
  const [amount, setAmount] = useState(e.quoted_amount ?? "");
  const [validUntil, setValidUntil] = useState(e.quote_valid_until ?? "");
  return (
    <article className="rounded-lg border border-line bg-white p-4">
      <header className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <p className="font-semibold">
            {e.name ?? (e.channel === "whatsapp" ? "WhatsApp visitor" : "Anonymous")}
            {e.business_name && <span className="font-normal">, {e.business_name}</span>}{" "}
            <span className="font-mono font-normal text-muted">{e.reference}</span>
          </p>
          <p className="text-sm text-muted">
            {[e.email && <a key="e" className="underline" href={`mailto:${e.email}`}>{e.email}</a>, e.phone, e.city].filter(Boolean).map((x, i) => <span key={i}>{i > 0 && ", "}{x}</span>)}
          </p>
        </div>
        <div className="flex items-center gap-2 text-sm">
          {e.enquiry_type === "wholesale" && <StatusBadge status="wholesale" label="Wholesale" />}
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
              {i.variant_name && ` (${i.variant_name})`}
              {i.quantity > 1 && <strong> × {i.quantity}</strong>}{" "}
              <span className="text-muted">{i.product_sku}, {i.price_at_enquiry} each when asked</span>
            </li>
          ))}
        </ul>
      )}
      {e.channel === "whatsapp" && !e.phone && (
        <p className="mt-2 text-xs text-muted">
          Recorded when the visitor opened WhatsApp; this doesn&rsquo;t prove they sent the message. Find reference {e.reference} in
          your WhatsApp chats, then mark it New or Contacted.
        </p>
      )}
      <div className="mt-3 grid gap-2 sm:grid-cols-[170px_1fr]">
        <select className="field-input" value={status} onChange={(ev) => setStatus(ev.target.value as Enquiry["status"])} aria-label="Status">
          {ENQUIRY_STATUSES.map((s) => <option key={s} value={s}>{label(s)}</option>)}
        </select>
        <input className="field-input" placeholder="Notes for the team" value={notes} onChange={(ev) => setNotes(ev.target.value)} aria-label="Notes" />
      </div>
      <div className="mt-2 grid gap-2 sm:grid-cols-[1fr_1fr_auto]">
        <label className="text-sm">
          <span className="text-muted">Quoted amount (₹, total)</span>
          <input className="field-input mt-1" inputMode="decimal" placeholder="Private, not shown to customers" value={amount} onChange={(ev) => setAmount(ev.target.value)} />
        </label>
        <label className="text-sm">
          <span className="text-muted">Quote valid until</span>
          <input className="field-input mt-1" type="date" value={validUntil} onChange={(ev) => setValidUntil(ev.target.value)} />
        </label>
        <Button
          className="self-end"
          disabled={busy}
          onClick={() => run(async () => {
            await call(`/admin/enquiries/${e.id}`, {
              method: "PATCH",
              body: {
                status, staff_notes: notes,
                ...(amount !== (e.quoted_amount ?? "") && amount ? { quoted_amount: amount } : {}),
                ...(validUntil !== (e.quote_valid_until ?? "") && validUntil ? { quote_valid_until: validUntil } : {}),
              },
            });
            onSaved();
          })}
        >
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
  const [type, setType] = useState("");
  const [q, setQ] = useState("");
  const [page, setPage] = useState(1);
  const { data, error, loading, reload } = useStaffData<Page<Enquiry>>(
    `/admin/enquiries${qs({ status, enquiry_type: type, q: q.trim(), page })}`,
  );
  return (
    <>
      <PageTitle title="Enquiries">
        <div className="flex flex-wrap gap-2">
          <input className="field-input w-48" type="search" placeholder="Reference, name, phone…" value={q} onChange={(e) => { setQ(e.target.value); setPage(1); }} aria-label="Search enquiries" />
          <select className="field-input w-auto" value={type} onChange={(e) => { setType(e.target.value); setPage(1); }} aria-label="Type">
            <option value="">Retail and wholesale</option><option value="retail">Retail</option><option value="wholesale">Wholesale</option>
          </select>
          <select className="field-input w-auto" value={status} onChange={(e) => { setStatus(e.target.value); setPage(1); }} aria-label="Status">
            <option value="">All statuses</option>
            {ENQUIRY_STATUSES.map((s) => <option key={s} value={s}>{label(s)}</option>)}
          </select>
        </div>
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
