"use client";

import { useState } from "react";

import { useAction, useStaffData } from "@/components/admin/hooks";
import { Button, Empty, ErrorNote, PageTitle, Pager, Spinner, StatusBadge } from "@/components/admin/ui";
import { qs } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { AdminCustomer } from "@/lib/customer-types";
import { dateTime } from "@/lib/format";
import type { Page } from "@/lib/types";

function DeletionCell({ c, onDone }: { c: AdminCustomer; onDone: () => void }) {
  const { call } = useAuth();
  const { busy, error, run } = useAction();
  const r = c.pending_deletion_request;
  if (!r) return <span className="text-muted">None</span>;
  return (
    <div className="space-y-1">
      <StatusBadge status="pending" label={`Requested ${dateTime(r.requested_at)}`} />
      {r.reason && <p className="max-w-xs text-xs text-muted">&ldquo;{r.reason}&rdquo;</p>}
      <Button
        variant="secondary"
        disabled={busy}
        onClick={() => {
          const note = prompt(
            "Mark this deletion request as handled. Do this only after the customer's data has been deleted or anonymised.\n\nNote (optional):",
          );
          if (note === null) return;
          void run(async () => {
            await call(`/admin/customers/${c.id}/deletion-request/handled`, { body: { note: note.trim() || null } });
            onDone();
          });
        }}
      >
        Mark handled
      </Button>
      <ErrorNote error={error} />
    </div>
  );
}

export default function CustomersPage() {
  const [q, setQ] = useState("");
  const [pendingOnly, setPendingOnly] = useState(false);
  const [page, setPage] = useState(1);
  const { data, error, loading, reload } = useStaffData<Page<AdminCustomer>>(
    `/admin/customers${qs({ q: q.trim(), pending_deletion: pendingOnly || null, page })}`,
  );
  return (
    <>
      <PageTitle title="Customers" />
      <div className="mb-4 flex flex-wrap items-center gap-4">
        <input
          className="field-input max-w-xs"
          placeholder="Search name, email or phone"
          value={q}
          onChange={(e) => { setQ(e.target.value); setPage(1); }}
          aria-label="Search customers"
        />
        <label className="flex items-center gap-2 text-sm">
          <input type="checkbox" checked={pendingOnly} onChange={(e) => { setPendingOnly(e.target.checked); setPage(1); }} />
          Only pending deletion requests
        </label>
      </div>
      <ErrorNote error={error} />
      {loading ? <Spinner /> : data && data.total === 0 ? (
        <Empty title="No customers found">Customers appear here after they create an account on the shop.</Empty>
      ) : data && (
        <>
          <div className="overflow-x-auto rounded-lg border border-line bg-white">
            <table className="w-full text-left text-sm">
              <thead className="bg-mist text-muted">
                <tr>
                  <th className="px-3 py-2 font-medium">Name</th>
                  <th className="px-3 py-2 font-medium">Joined</th>
                  <th className="px-3 py-2 font-medium">Enquiries</th>
                  <th className="px-3 py-2 font-medium">Marketing</th>
                  <th className="px-3 py-2 font-medium">Deletion request</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {data.items.map((c) => (
                  <tr key={c.id} className="align-top">
                    <td className="px-3 py-2">
                      <p className="font-medium">{c.full_name || "No name given"}</p>
                      <p className="text-xs text-muted">{c.email}{c.email && !c.email_verified && " (unverified)"}</p>
                      {(c.phone || c.city) && <p className="text-xs text-muted">{[c.phone, c.city].filter(Boolean).join(", ")}</p>}
                    </td>
                    <td className="px-3 py-2 text-muted">{dateTime(c.joined_at)}</td>
                    <td className="px-3 py-2">{c.enquiry_count}</td>
                    <td className="px-3 py-2">{c.marketing_consent ? "Agreed" : "No"}</td>
                    <td className="px-3 py-2"><DeletionCell c={c} onDone={reload} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <Pager page={data.page} pages={data.pages} onPage={setPage} />
        </>
      )}
      <p className="mt-4 text-sm text-muted">
        Customer accounts are optional and created by shoppers themselves; they never give access to this console.
      </p>
    </>
  );
}
