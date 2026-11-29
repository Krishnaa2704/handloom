"use client";

import Link from "next/link";
import { useState } from "react";

import { mediaUrl, qs } from "@/lib/api";
import { dateTime, money, statusLabel } from "@/lib/format";
import type { Page, ProductStaffListItem } from "@/lib/types";

import { endpoints, type Mode } from "./endpoints";
import { useStaffData } from "./hooks";
import { Empty, ErrorNote, Pager, Spinner, StatusBadge } from "./ui";

const STATUSES = ["draft", "submitted", "under_review", "changes_requested", "approved", "published", "rejected", "archived"];

export function ProductTable({ mode, initialStatus = "", sort, emptyText }: {
  mode: Mode; initialStatus?: string; sort?: string; emptyText?: string;
}) {
  const ep = endpoints(mode);
  const [status, setStatus] = useState(initialStatus);
  const [q, setQ] = useState("");
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const { data, error, loading } = useStaffData<Page<ProductStaffListItem>>(
    `${ep.list}${qs({ status, q: search, page, page_size: 20, sort })}`,
  );

  return (
    <div className="rounded-lg border border-line bg-white">
      <div className="flex flex-wrap items-center gap-2 border-b border-line p-3">
        <form onSubmit={(e) => { e.preventDefault(); setSearch(q); setPage(1); }} className="flex gap-2">
          <input className="field-input w-56" placeholder="Search name or SKU" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Search" />
        </form>
        <select className="field-input w-auto" value={status} onChange={(e) => { setStatus(e.target.value); setPage(1); }} aria-label="Status">
          <option value="">All statuses</option>
          {mode === "admin" && <option value="awaiting_review">Awaiting review</option>}
          {mode === "admin" && <option value="active">Everything except archived</option>}
          {STATUSES.map((s) => <option key={s} value={s}>{statusLabel[s]}</option>)}
        </select>
        {data && <span className="ml-auto text-sm text-muted">{data.total} products</span>}
      </div>
      <ErrorNote error={error} />
      {loading ? <Spinner /> : data && data.items.length === 0 ? (
        <div className="p-6"><Empty title={emptyText ?? "No products here"}>Try another status or search.</Empty></div>
      ) : data && (
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-mist text-muted">
              <tr>
                <th className="px-3 py-2 font-medium">Saree</th>
                <th className="px-3 py-2 font-medium">Status</th>
                <th className="px-3 py-2 font-medium">Price</th>
                <th className="px-3 py-2 font-medium">Photos</th>
                <th className="px-3 py-2 font-medium">{mode === "admin" ? "Submitted by" : "Updated"}</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {data.items.map((p) => (
                <tr key={p.id} className="hover:bg-mist/60">
                  <td className="px-3 py-2">
                    <Link href={ep.editPage(p.id)} className="flex items-center gap-3">
                      {p.thumb_url ? (
                        /* eslint-disable-next-line @next/next/no-img-element */
                        <img src={mediaUrl(p.thumb_url)!} alt="" className="h-14 w-11 rounded object-cover" />
                      ) : <span className="grid h-14 w-11 place-items-center rounded bg-mist text-xs text-muted">none</span>}
                      <span>
                        <span className="block font-semibold hover:text-rani">{p.name}</span>
                        <span className="text-xs text-muted">{p.sku}{p.category ? `, ${p.category}` : ""}</span>
                        {p.status === "rejected" && p.rejection_reason && <span className="block text-xs text-rani">{p.rejection_reason}</span>}
                      </span>
                    </Link>
                  </td>
                  <td className="px-3 py-2"><StatusBadge status={p.status} /></td>
                  <td className="px-3 py-2">{money(p.price)}</td>
                  <td className="px-3 py-2">{p.image_count}</td>
                  <td className="px-3 py-2 text-muted">
                    {mode === "admin"
                      ? <>{p.submitted_by?.full_name ?? p.created_by?.full_name ?? ""}<span className="block text-xs">{dateTime(p.submitted_at ?? p.updated_at)}</span></>
                      : dateTime(p.updated_at)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {data && <div className="px-3 pb-3"><Pager page={data.page} pages={data.pages} onPage={setPage} /></div>}
    </div>
  );
}
