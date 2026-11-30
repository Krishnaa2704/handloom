"use client";

import { useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";

import { useStaffData } from "@/components/admin/hooks";
import { KIND_LABEL, LocationSelect, itemLabel, signed, useLocations } from "@/components/admin/stock/shared";
import type { Movement } from "@/components/admin/stock/types";
import { Empty, ErrorNote, PageTitle, Pager, Spinner } from "@/components/admin/ui";
import { qs } from "@/lib/api";
import { dateTime } from "@/lib/format";
import type { Page } from "@/lib/types";

function Movements() {
  const params = useSearchParams();
  const { locations } = useLocations();
  const [q, setQ] = useState(params.get("q") ?? "");
  const [location, setLocation] = useState<number | "">("");
  const [kind, setKind] = useState("");
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [page, setPage] = useState(1);
  const reset = <T,>(set: (v: T) => void) => (v: T) => { set(v); setPage(1); };
  const { data, error, loading } = useStaffData<Page<Movement>>(
    `/admin/inventory/movements${qs({ q: q.trim(), location_id: location, kind, date_from: from, date_to: to, page })}`,
  );
  return (
    <>
      <div className="mb-4 flex flex-wrap gap-2">
        <input className="field-input w-56" type="search" placeholder="SKU, saree or reference" aria-label="Search movements"
          value={q} onChange={(e) => reset(setQ)(e.target.value)} />
        <LocationSelect className="w-auto" value={location} onChange={reset(setLocation)} locations={locations} allowAll="All locations" />
        <select className="field-input w-auto" aria-label="Kind" value={kind} onChange={(e) => reset(setKind)(e.target.value)}>
          <option value="">All kinds</option>
          <option value="sale_retail,sale_bulk">All sales</option>
          {Object.entries(KIND_LABEL).map(([k, l]) => <option key={k} value={k}>{l}</option>)}
        </select>
        <label className="flex items-center gap-1 text-sm">From <input className="field-input w-auto" type="date" value={from} onChange={(e) => reset(setFrom)(e.target.value)} /></label>
        <label className="flex items-center gap-1 text-sm">To <input className="field-input w-auto" type="date" value={to} onChange={(e) => reset(setTo)(e.target.value)} /></label>
      </div>
      <ErrorNote error={error} />
      {loading ? <Spinner /> : data && data.items.length === 0 ? <Empty title="No movements match" /> : data && (
        <>
          <p className="mb-2 text-sm text-muted">{data.total} movement{data.total === 1 ? "" : "s"}</p>
          <div className="overflow-x-auto rounded-lg border border-line bg-white">
            <table className="w-full text-sm">
              <thead className="bg-mist text-left text-muted">
                <tr><th className="px-3 py-2">When</th><th className="px-3 py-2">Kind</th><th className="px-3 py-2">Saree</th><th className="px-3 py-2">Location</th><th className="px-3 py-2 text-right">Change</th><th className="px-3 py-2 text-right">After</th><th className="px-3 py-2">By</th><th className="px-3 py-2">Reference / reason</th></tr>
              </thead>
              <tbody>
                {data.items.map((m) => (
                  <tr key={m.id} className="border-t border-line align-top">
                    <td className="whitespace-nowrap px-3 py-2">{dateTime(m.created_at)}</td>
                    <td className="px-3 py-2">{KIND_LABEL[m.kind] ?? m.kind}</td>
                    <td className="px-3 py-2"><span className="font-mono">{m.item.sku}</span> <span className="text-muted">{itemLabel(m.item)}</span></td>
                    <td className="px-3 py-2">{m.location.code}</td>
                    <td className={`px-3 py-2 text-right font-semibold ${m.quantity < 0 ? "text-rani" : "text-parrot"}`}>{signed(m.quantity)}</td>
                    <td className="px-3 py-2 text-right">{m.balance_after}</td>
                    <td className="px-3 py-2">{m.actor?.full_name ?? ""}</td>
                    <td className="px-3 py-2 text-muted">{[m.reference, m.reason].filter(Boolean).join(", ")}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <Pager page={data.page} pages={data.pages} onPage={setPage} />
        </>
      )}
    </>
  );
}

export default function MovementsPage() {
  return (
    <>
      <PageTitle title="Stock movements" />
      <Suspense><Movements /></Suspense>
    </>
  );
}
