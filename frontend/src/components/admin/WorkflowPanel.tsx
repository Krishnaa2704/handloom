"use client";

import { useState } from "react";

import { useAuth } from "@/lib/auth";
import { actionLabel, dateTime, statusLabel } from "@/lib/format";
import type { ProductStaff } from "@/lib/types";

import { endpoints, type Mode } from "./endpoints";
import { useAction } from "./hooks";
import { Button, Card, ErrorNote, StatusBadge } from "./ui";

const HISTORY: Record<string, string> = {
  created: "created the listing", submitted: "submitted it for review", review_started: "started the review",
  changes_requested: "requested changes", approved: "approved it", rejected: "rejected it", published: "published it",
  unpublished: "unpublished it", archived: "archived it", restored: "restored it", reopened: "reopened it", comment: "commented",
};
const NEEDS_COMMENT = new Set(["reject", "request_changes", "comment"]);
const TONE: Record<string, "primary" | "danger" | "success" | "secondary"> = {
  approve: "success", publish: "success", submit: "primary", reject: "danger",
  archive: "secondary", unpublish: "secondary", request_changes: "secondary", start_review: "primary",
};

export function WorkflowPanel({ mode, product, onChange }: { mode: Mode; product: ProductStaff; onChange: (p: ProductStaff) => void }) {
  const ep = endpoints(mode);
  const { call } = useAuth();
  const { busy, error, run } = useAction();
  const [comment, setComment] = useState("");
  const actions = product.allowed_actions;

  const act = (action: string) =>
    run(async () => {
      if (NEEDS_COMMENT.has(action) && !comment.trim()) {
        throw new Error(action === "reject" ? "Write the reason for rejecting in the box above." : "Write a comment in the box above first.");
      }
      if (action === "archive" && !confirm("Archive this product? It will leave the store and can be restored later.")) return;
      const body = comment.trim() ? { comment: comment.trim() } : undefined;
      onChange(await call<ProductStaff>(ep.action(product.id, action), { method: "POST", body }));
      setComment("");
    });

  return (
    <Card title={<span className="flex items-center gap-2">Review status <StatusBadge status={product.status} /></span>}>
      {product.status === "rejected" && product.rejection_reason && (
        <p className="mb-3 rounded-md bg-[#fdf0f4] p-3 text-sm"><strong>Reason:</strong> {product.rejection_reason}</p>
      )}
      {product.status === "changes_requested" && (
        <p className="mb-3 rounded-md bg-zari-light/50 p-3 text-sm">Changes were requested. Read the latest note below, edit the listing, then submit it again.</p>
      )}
      {mode === "worker" && ["submitted", "under_review"].includes(product.status) && (
        <p className="mb-3 text-sm text-muted">Waiting for an admin. You can&rsquo;t edit while it&rsquo;s being reviewed.</p>
      )}
      {actions.length > 0 && (
        <>
          <label className="block text-sm font-medium" htmlFor="wf-comment">
            Note {mode === "admin" ? "(required to reject or request changes)" : "for the reviewer"}
          </label>
          <textarea id="wf-comment" rows={3} className="field-input mt-1" value={comment} onChange={(e) => setComment(e.target.value)} maxLength={4000} />
          <div className="mt-3 flex flex-wrap gap-2">
            {actions.map((a) => (
              <Button key={a} variant={a === "comment" ? "ghost" : TONE[a] ?? "secondary"} disabled={busy} onClick={() => act(a)}>
                {actionLabel[a] ?? a}
              </Button>
            ))}
          </div>
        </>
      )}
      {mode === "admin" && product.status === "submitted" && product.submitted_by && product.allowed_actions.indexOf("approve") < 0 && (
        <p className="mt-2 text-sm text-muted">You submitted this yourself, so another admin has to approve it.</p>
      )}
      <div className="mt-3"><ErrorNote error={error} /></div>

      <h3 className="mt-6 font-sans text-sm font-semibold text-muted">History</h3>
      <ol className="mt-2 space-y-3 border-l-2 border-line pl-4">
        {product.reviews.map((r) => (
          <li key={r.id} className="text-sm">
            <p>
              <strong>{r.author?.full_name ?? "System"}</strong>{" "}
              {HISTORY[r.action] ?? r.action.replace(/_/g, " ")}
              {r.to_status && r.action !== "comment" && <span className="text-muted"> ({statusLabel[r.to_status]})</span>}
            </p>
            {r.comment && <p className="mt-0.5 rounded bg-mist px-2 py-1">{r.comment}</p>}
            <p className="text-xs text-muted">{dateTime(r.created_at)}</p>
          </li>
        ))}
      </ol>
    </Card>
  );
}
