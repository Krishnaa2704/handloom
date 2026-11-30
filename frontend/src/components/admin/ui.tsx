"use client";

import { ApiError } from "@/lib/api";
import { statusLabel } from "@/lib/format";

export function Button({
  variant = "primary",
  className = "",
  ...props
}: React.ButtonHTMLAttributes<HTMLButtonElement> & { variant?: "primary" | "secondary" | "danger" | "ghost" | "success" }) {
  const styles = {
    primary: "bg-ink text-white hover:bg-neel",
    secondary: "border border-line bg-white hover:border-ink/40",
    danger: "bg-rani text-white hover:bg-rani-dark",
    success: "bg-parrot text-white hover:bg-[#256a42]",
    ghost: "text-neel hover:bg-mist",
  }[variant];
  return (
    <button
      type="button"
      {...props}
      className={`inline-flex items-center justify-center gap-1.5 rounded-md px-3.5 py-2 text-sm font-semibold transition disabled:cursor-not-allowed disabled:opacity-50 ${styles} ${className}`}
    />
  );
}

export function Field({ label, hint, error, children, className = "" }: {
  label: string; hint?: string; error?: string; children: React.ReactNode; className?: string;
}) {
  return (
    <label className={`block ${className}`}>
      <span className="text-sm font-medium">{label}</span>
      <div className="mt-1">{children}</div>
      {hint && !error && <span className="mt-0.5 block text-xs text-muted">{hint}</span>}
      {error && <span className="mt-0.5 block text-xs font-medium text-rani">{error}</span>}
    </label>
  );
}

export function Card({ title, actions, children, className = "" }: {
  title?: React.ReactNode; actions?: React.ReactNode; children: React.ReactNode; className?: string;
}) {
  return (
    <section className={`rounded-lg border border-line bg-white ${className}`}>
      {(title || actions) && (
        <header className="flex flex-wrap items-center justify-between gap-2 border-b border-line px-5 py-3">
          {title && <h2 className="font-sans text-base font-semibold">{title}</h2>}
          {actions}
        </header>
      )}
      <div className="p-5">{children}</div>
    </section>
  );
}

const statusTone: Record<string, string> = {
  draft: "bg-mist text-muted",
  submitted: "bg-neel-soft text-neel",
  under_review: "bg-neel-soft text-neel",
  changes_requested: "bg-zari-light text-ink",
  approved: "bg-[#dff0e6] text-parrot",
  published: "bg-parrot text-white",
  rejected: "bg-[#fbe1ea] text-rani-dark",
  archived: "bg-mist text-muted line-through",
  pending: "bg-zari-light text-ink",
  queued: "bg-mist text-muted",
  running: "bg-neel-soft text-neel",
  succeeded: "bg-[#dff0e6] text-parrot",
  failed: "bg-[#fbe1ea] text-rani-dark",
  cancelled: "bg-mist text-muted",
  initiated: "bg-zari-light text-ink",
  new: "bg-rani text-white",
  contacted: "bg-neel-soft text-neel",
  quoted: "bg-neel text-white",
  converted: "bg-parrot text-white",
  closed: "bg-mist text-muted",
  spam: "bg-mist text-muted line-through",
  wholesale: "bg-ink text-white",
  retail: "bg-mist text-ink",
};

export function StatusBadge({ status, label }: { status: string; label?: string }) {
  return (
    <span className={`inline-block whitespace-nowrap rounded-full px-2.5 py-0.5 text-xs font-semibold ${statusTone[status] ?? "bg-mist"}`}>
      {label ?? statusLabel[status] ?? status.replace(/_/g, " ")}
    </span>
  );
}

export function ErrorNote({ error }: { error: unknown }) {
  if (!error) return null;
  const msg = error instanceof ApiError || error instanceof Error ? error.message : String(error);
  const details = error instanceof ApiError ? error.fieldErrors : [];
  return (
    <div role="alert" className="rounded-md border border-rani/30 bg-[#fdf0f4] px-4 py-3 text-sm text-rani-dark">
      <p className="font-semibold">{msg}</p>
      {details.length > 0 && (
        <ul className="mt-1 list-disc pl-5">
          {details.map((d, i) => <li key={i}>{d.field ? `${d.field.replace(/_/g, " ")}: ` : ""}{d.message.replace(/^Value error, /, "")}</li>)}
        </ul>
      )}
    </div>
  );
}

export function Spinner({ label = "Loading" }: { label?: string }) {
  return (
    <div role="status" className="flex items-center gap-3 p-6 text-muted">
      <span className="h-5 w-5 animate-spin rounded-full border-2 border-line border-t-rani" />
      {label}…
    </div>
  );
}

export function Empty({ title, children }: { title: string; children?: React.ReactNode }) {
  return (
    <div className="rounded-lg border border-dashed border-line p-10 text-center">
      <p className="font-semibold">{title}</p>
      {children && <div className="mt-2 text-sm text-muted">{children}</div>}
    </div>
  );
}

export function PageTitle({ title, children }: { title: string; children?: React.ReactNode }) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-3">
      <h1 className="text-4xl">{title}</h1>
      <div className="flex flex-wrap gap-2">{children}</div>
    </div>
  );
}

export function Pager({ page, pages, onPage }: { page: number; pages: number; onPage: (n: number) => void }) {
  if (pages <= 1) return null;
  return (
    <div className="mt-4 flex items-center justify-end gap-2 text-sm">
      <Button variant="secondary" disabled={page <= 1} onClick={() => onPage(page - 1)}>Previous</Button>
      <span className="text-muted">Page {page} of {pages}</span>
      <Button variant="secondary" disabled={page >= pages} onClick={() => onPage(page + 1)}>Next</Button>
    </div>
  );
}
