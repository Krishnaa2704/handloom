"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { Notice, RequireCustomer } from "@/components/shop/AccountUI";
import { friendlyCustomerError, useCustomer } from "@/lib/customer-auth";
import type { MyEnquiry } from "@/lib/customer-types";
import { dateTime } from "@/lib/format";
import type { Page } from "@/lib/types";

const STATUS: Record<string, string> = {
  initiated: "WhatsApp opened",
  new: "Received",
  contacted: "We've replied",
  quoted: "Quotation sent",
  converted: "Completed",
  closed: "Closed",
};

function Enquiries() {
  const { call } = useCustomer();
  const [page, setPage] = useState(1);
  const [data, setData] = useState<Page<MyEnquiry> | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    let alive = true;
    call<Page<MyEnquiry>>(`/me/enquiries?page=${page}&page_size=10`)
      .then((d) => alive && (setData(d), setError("")))
      .catch((err) => alive && setError(friendlyCustomerError(err)));
    return () => {
      alive = false;
    };
  }, [call, page]);

  if (error) return <div className="mt-8"><Notice tone="error">{error}</Notice></div>;
  if (!data) return <p className="mt-8 text-muted" role="status">Loading your enquiries…</p>;
  if (data.total === 0) {
    return (
      <div className="mt-8 rounded-lg bg-mist p-8">
        <p className="display text-2xl">No enquiries yet</p>
        <p className="mt-2 text-muted">Enquiries you send while signed in appear here. Ones sent before you signed in are not added.</p>
      </div>
    );
  }
  return (
    <div className="mt-8">
      <p className="mb-4 text-sm text-muted">Only enquiries sent while signed in to this account are listed.</p>
      <ul className="space-y-4">
        {data.items.map((e) => (
          <li key={e.reference} className="rounded-lg border border-line p-5">
            <div className="flex flex-wrap items-baseline justify-between gap-2">
              <p className="font-mono font-semibold">{e.reference}</p>
              <p className="text-sm">
                <span className="rounded-full bg-mist px-2.5 py-0.5 font-semibold">{STATUS[e.status] ?? e.status}</span>{" "}
                <span className="text-muted">{dateTime(e.created_at)}</span>
              </p>
            </div>
            <p className="mt-1 text-sm text-muted">
              {e.enquiry_type === "wholesale" ? "Wholesale quotation" : "Enquiry"} by {e.channel === "whatsapp" ? "WhatsApp" : "form"}
            </p>
            {e.items.length > 0 && (
              <ul className="mt-3 space-y-1">
                {e.items.map((i, n) => (
                  <li key={n}>
                    {i.product_available ? <Link href={`/sarees/${i.product_slug}`} className="font-medium underline">{i.product_name}</Link> : <span className="font-medium">{i.product_name}</span>}
                    {i.variant_name && ` (${i.variant_name})`} <span className="text-muted">× {i.quantity}, {i.price_at_enquiry} each when asked</span>
                  </li>
                ))}
              </ul>
            )}
            {e.message && <p className="mt-3 whitespace-pre-line rounded bg-mist p-3 text-sm">{e.message}</p>}
          </li>
        ))}
      </ul>
      {data.pages > 1 && (
        <div className="mt-6 flex items-center gap-3 text-sm">
          <button className="rounded-md border border-line px-4 py-2 disabled:opacity-50" disabled={page <= 1} onClick={() => setPage(page - 1)}>Newer</button>
          <span className="text-muted">Page {data.page} of {data.pages}</span>
          <button className="rounded-md border border-line px-4 py-2 disabled:opacity-50" disabled={page >= data.pages} onClick={() => setPage(page + 1)}>Older</button>
        </div>
      )}
    </div>
  );
}

export default function MyEnquiriesPage() {
  return (
    <RequireCustomer>
      <Enquiries />
    </RequireCustomer>
  );
}
