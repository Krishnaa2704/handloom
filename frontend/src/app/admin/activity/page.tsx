"use client";

import Link from "next/link";
import { useState } from "react";

import { useStaffData } from "@/components/admin/hooks";
import { ErrorNote, PageTitle, Pager, Spinner } from "@/components/admin/ui";
import { qs } from "@/lib/api";
import { dateTime } from "@/lib/format";
import type { AuditEntry, Page } from "@/lib/types";

const TYPES = ["", "product", "image", "ai_job", "ai_output", "enquiry", "user", "categories", "materials", "colors"];

export default function ActivityPage() {
  const [type, setType] = useState("");
  const [action, setAction] = useState("");
  const [page, setPage] = useState(1);
  const { data, error, loading } = useStaffData<Page<AuditEntry>>(`/admin/audit-logs${qs({ entity_type: type, action, page, page_size: 50 })}`);
  return (
    <>
      <PageTitle title="Activity log">
        <select className="field-input w-auto" value={type} onChange={(e) => { setType(e.target.value); setPage(1); }} aria-label="Type">
          {TYPES.map((t) => <option key={t} value={t}>{t ? t.replace("_", " ") : "Everything"}</option>)}
        </select>
        <input className="field-input w-48" placeholder="Action starts with…" value={action} onChange={(e) => { setAction(e.target.value); setPage(1); }} aria-label="Action" />
      </PageTitle>
      <ErrorNote error={error} />
      {loading ? <Spinner /> : data && (
        <div className="overflow-x-auto rounded-lg border border-line bg-white">
          <table className="w-full text-left text-sm">
            <thead className="bg-mist text-muted"><tr><th className="px-3 py-2 font-medium">When</th><th className="px-3 py-2 font-medium">Who</th><th className="px-3 py-2 font-medium">Action</th><th className="px-3 py-2 font-medium">Record</th><th className="px-3 py-2 font-medium">Details</th></tr></thead>
            <tbody className="divide-y divide-line">
              {data.items.map((a) => (
                <tr key={a.id} className="align-top">
                  <td className="whitespace-nowrap px-3 py-2 text-muted">{dateTime(a.created_at)}</td>
                  <td className="px-3 py-2">{a.actor?.full_name ?? "Customer / system"}<span className="block text-xs text-muted">{a.ip_address}</span></td>
                  <td className="px-3 py-2 font-medium">{a.action}</td>
                  <td className="px-3 py-2">
                    {a.entity_type === "product" && a.entity_id
                      ? <Link className="text-neel underline" href={`/admin/products/${a.entity_id}`}>product #{a.entity_id}</Link>
                      : `${a.entity_type}${a.entity_id ? ` #${a.entity_id}` : ""}`}
                  </td>
                  <td className="max-w-md px-3 py-2"><code className="break-words text-xs text-muted">{JSON.stringify(a.details)}</code></td>
                </tr>
              ))}
            </tbody>
          </table>
          <div className="px-3 pb-3"><Pager page={data.page} pages={data.pages} onPage={setPage} /></div>
        </div>
      )}
    </>
  );
}
