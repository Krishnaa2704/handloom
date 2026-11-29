"use client";

import { useEffect, useState } from "react";

import { AiJobCard } from "@/components/admin/AiJobCard";
import { useStaffData } from "@/components/admin/hooks";
import { Empty, ErrorNote, PageTitle, Pager, Spinner } from "@/components/admin/ui";
import { qs } from "@/lib/api";
import type { AIJob, Page } from "@/lib/types";

const TABS: [string, string][] = [["pending", "Needs review"], ["", "All jobs"], ["failed", "Failed"]];

export default function AiQueue() {
  const [tab, setTab] = useState("pending");
  const [page, setPage] = useState(1);
  const params = tab === "pending" ? { review: "pending" } : { status: tab };
  const { data, error, loading, reload } = useStaffData<Page<AIJob>>(`/admin/ai/jobs${qs({ ...params, page, page_size: 12 })}`);
  const busy = data?.items.some((j) => j.status === "queued" || j.status === "running");

  useEffect(() => {
    if (!busy) return;
    const t = setInterval(reload, 2500);
    return () => clearInterval(t);
  }, [busy, reload]);

  return (
    <>
      <PageTitle title="AI model previews" />
      <p className="-mt-3 mb-5 max-w-3xl text-muted">
        Compare each preview with its original photo. Approve only if the colour, border, pallu and zari match. Approved previews appear after the real photos, labelled AI.
        Start a new preview from a product&rsquo;s page.
      </p>
      <div className="mb-5 flex gap-1 rounded-lg bg-white p-1 shadow-sm" role="tablist">
        {TABS.map(([v, l]) => (
          <button key={v} role="tab" aria-selected={tab === v} onClick={() => { setTab(v); setPage(1); }}
            className={`rounded-md px-4 py-2 text-sm font-semibold ${tab === v ? "bg-ink text-white" : "text-muted hover:bg-mist"}`}>{l}</button>
        ))}
      </div>
      <ErrorNote error={error} />
      {loading ? <Spinner /> : data && data.items.length === 0 ? (
        <Empty title={tab === "pending" ? "No previews waiting for review" : "No jobs here"} />
      ) : data && (
        <>
          <div className="grid gap-4 md:grid-cols-2 2xl:grid-cols-3">
            {data.items.map((j) => <AiJobCard key={j.id} job={j} onChange={reload} />)}
          </div>
          <Pager page={data.page} pages={data.pages} onPage={setPage} />
        </>
      )}
    </>
  );
}
