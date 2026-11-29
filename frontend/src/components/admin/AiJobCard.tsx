"use client";

import Link from "next/link";
import { useState } from "react";

import { useAuth } from "@/lib/auth";
import { mediaUrl } from "@/lib/api";
import { dateTime } from "@/lib/format";
import type { AIJob } from "@/lib/types";

import { useAction } from "./hooks";
import { Button, ErrorNote, StatusBadge } from "./ui";

export function AiJobCard({ job, onChange, showProduct = true }: { job: AIJob; onChange: () => void; showProduct?: boolean }) {
  const { call } = useAuth();
  const { busy, error, run } = useAction();
  const [reason, setReason] = useState("");
  const [rejecting, setRejecting] = useState(false);
  const out = job.outputs[0];

  const post = (path: string, body?: unknown) => run(async () => {
    await call(`/admin/ai/jobs/${job.id}/${path}`, { method: "POST", body });
    setRejecting(false);
    onChange();
  });

  return (
    <article className="rounded-lg border border-line bg-white p-4">
      <header className="flex flex-wrap items-center justify-between gap-2">
        <div>
          {showProduct && <Link href={`/admin/products/${job.product_id}`} className="font-semibold hover:text-rani">{job.product_name}</Link>}
          <p className="text-xs text-muted">Job #{job.id}, {job.provider}, {dateTime(job.created_at)}{job.requested_by ? `, by ${job.requested_by.full_name}` : ""}</p>
        </div>
        <div className="flex gap-1.5">
          <StatusBadge status={job.status} />
          {out && <StatusBadge status={out.review_status} label={out.review_status === "pending" ? "Needs review" : out.review_status === "approved" ? "On store" : "Rejected"} />}
        </div>
      </header>
      <div className="mt-3 grid grid-cols-2 gap-3">
        <figure>
          <figcaption className="mb-1 text-xs font-medium text-muted">Original photo</figcaption>
          <div className="aspect-[3/4] overflow-hidden rounded bg-mist">
            {job.source_image && (
              /* eslint-disable-next-line @next/next/no-img-element */
              <img src={mediaUrl(job.source_image.thumb_url)!} alt="Source" className="h-full w-full object-cover" />
            )}
          </div>
        </figure>
        <figure>
          <figcaption className="mb-1 text-xs font-medium text-muted">AI preview</figcaption>
          <div className="grid aspect-[3/4] place-items-center overflow-hidden rounded bg-mist text-center text-xs text-muted">
            {out?.image ? (
              <a href={mediaUrl(out.image.url)!} target="_blank" rel="noreferrer" className="h-full w-full">
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img src={mediaUrl(out.image.thumb_url)!} alt="AI generated preview" className="h-full w-full object-cover" />
              </a>
            ) : job.status === "failed" ? <span className="p-2 text-rani">{job.error_message}</span>
              : job.status === "cancelled" ? "Cancelled" : <span className="animate-pulse">Generating…</span>}
          </div>
        </figure>
      </div>
      <p className="mt-2 text-xs text-muted">
        {Object.entries(job.params).filter(([, v]) => v).map(([k, v]) => `${k.replace(/_/g, " ")}: ${String(v).replace(/_/g, " ")}`).join("; ")}
      </p>
      <details className="mt-1 text-xs">
        <summary className="cursor-pointer text-neel">Prompt sent</summary>
        <pre className="mt-1 whitespace-pre-wrap rounded bg-mist p-2 font-sans">{job.prompt}</pre>
      </details>
      {out?.rejection_reason && <p className="mt-2 text-sm text-rani">Rejected: {out.rejection_reason}</p>}
      <ErrorNote error={error} />
      <div className="mt-3 flex flex-wrap gap-2">
        {out?.review_status === "pending" && !rejecting && (
          <>
            <Button variant="success" disabled={busy} onClick={() => post("approve")}>Approve for store</Button>
            <Button variant="secondary" disabled={busy} onClick={() => setRejecting(true)}>Reject</Button>
          </>
        )}
        {job.can_retry && <Button variant="secondary" disabled={busy} onClick={() => post("retry")}>Retry (attempt {job.attempts + 1})</Button>}
        {job.status === "queued" && <Button variant="ghost" disabled={busy} onClick={() => post("cancel")}>Cancel</Button>}
      </div>
      {rejecting && (
        <form className="mt-2 flex gap-2" onSubmit={(e) => { e.preventDefault(); void post("reject", { reason }); }}>
          <input className="field-input" placeholder="What's wrong? e.g. border colour changed" value={reason} onChange={(e) => setReason(e.target.value)} required minLength={3} />
          <Button type="submit" variant="danger" disabled={busy}>Reject</Button>
          <Button variant="ghost" onClick={() => setRejecting(false)}>Cancel</Button>
        </form>
      )}
    </article>
  );
}
