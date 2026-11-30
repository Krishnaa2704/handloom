"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { mediaUrl, qs } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { dateTime, money } from "@/lib/format";
import type { Page } from "@/lib/types";

import { Empty, ErrorNote, Spinner, StatusBadge } from "../admin/ui";
import type { WorkerItem } from "./form";

const TABS = [
  ["all", "All"],
  ["drafts", "Drafts"],
  ["changes", "Needs changes"],
  ["in_review", "Waiting for review"],
  ["rejected", "Rejected"],
  ["approved", "Approved & live"],
  ["archived", "Archived"],
] as const;
type Tab = (typeof TABS)[number][0];
const TAB_KEY = "hl-worker-tab";

/** The worker's own sarees by status, newest activity first, with reviewer feedback up front. */
export function SubmissionList() {
  const { call } = useAuth();
  const [tab, setTab] = useState<Tab>(() => {
    try {
      return (sessionStorage.getItem(TAB_KEY) as Tab) || "all";
    } catch {
      return "all";
    }
  });
  const [q, setQ] = useState("");
  const [search, setSearch] = useState("");
  const [counts, setCounts] = useState<Record<string, number> | null>(null);
  const [items, setItems] = useState<WorkerItem[]>([]);
  const [page, setPage] = useState(1);
  const [pages, setPages] = useState(1);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<unknown>(null);

  useEffect(() => {
    call<{ counts: Record<string, number> }>("/worker/summary").then((r) => setCounts(r.counts)).catch(() => undefined);
  }, [call]);

  useEffect(() => {
    let alive = true;
    call<Page<WorkerItem>>(`/worker/submissions${qs({ tab, q: search, page, page_size: 20 })}`)
      .then((r) => {
        if (!alive) return;
        setItems((prev) => (page === 1 ? r.items : [...prev, ...r.items]));
        setPages(r.pages);
        setError(null);
      })
      .catch((e) => alive && setError(e))
      .finally(() => alive && setLoading(false));
    return () => {
      alive = false;
    };
  }, [call, tab, search, page]);

  const choose = (t: Tab) => {
    setTab(t);
    setPage(1);
    setLoading(true);
    try {
      sessionStorage.setItem(TAB_KEY, t);
    } catch {
      /* not essential */
    }
  };

  const visibleTabs = TABS.filter(([t]) => t !== "archived" || (counts?.archived ?? 0) > 0);

  return (
    <div className="mx-auto max-w-3xl">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <h1 className="text-3xl sm:text-4xl">My sarees</h1>
        <Link href="/admin/submissions/new" className="inline-flex min-h-12 items-center rounded-md bg-ink px-5 font-semibold text-white hover:bg-neel">+ New saree</Link>
      </div>
      <p className="mt-2 text-sm text-muted">Photograph a saree, fill in the details (they save as you go) and submit it. An admin reviews it before it goes on the store.</p>

      <nav aria-label="Filter by status" className="scrollbar-none -mx-4 mt-4 flex gap-2 overflow-x-auto px-4 pb-1">
        {visibleTabs.map(([t, label]) => {
          const n = counts?.[t];
          const hot = t === "changes" && (n ?? 0) > 0;
          return (
            <button key={t} type="button" onClick={() => choose(t)} aria-pressed={tab === t}
              className={`min-h-11 shrink-0 whitespace-nowrap rounded-full border px-4 text-sm ${tab === t ? "border-ink bg-ink text-white" : hot ? "border-rani bg-white font-semibold text-rani" : "border-line bg-white"}`}>
              {label}{n !== undefined ? ` (${n})` : ""}
            </button>
          );
        })}
      </nav>

      <form className="mt-3 flex gap-2" role="search" onSubmit={(e) => { e.preventDefault(); setSearch(q.trim()); setPage(1); setLoading(true); }}>
        <input className="field-input min-h-11 min-w-0 flex-1" placeholder="Search name or SKU" aria-label="Search name or SKU" value={q} onChange={(e) => setQ(e.target.value)} />
        <button type="submit" className="min-h-11 rounded-md border border-line bg-white px-4 text-sm font-semibold">Search</button>
      </form>

      <div className="mt-4"><ErrorNote error={error} /></div>
      {loading && page === 1 ? <Spinner /> : items.length === 0 ? (
        <Empty title={tab === "all" ? "You haven't added any sarees yet" : "Nothing here"}>
          {tab === "all" ? <Link href="/admin/submissions/new" className="text-neel underline">Add your first saree</Link> : "Try another status."}
        </Empty>
      ) : (
        <ul className="space-y-3">
          {items.map((p) => (
            <li key={p.id}>
              <Link href={`/admin/submissions/${p.id}`} className="flex gap-3 rounded-lg border border-line bg-white p-3 hover:border-ink/40">
                {p.thumb_url ? (
                  /* eslint-disable-next-line @next/next/no-img-element */
                  <img src={mediaUrl(p.thumb_url)!} alt="" className="h-20 w-16 shrink-0 rounded object-cover" loading="lazy" />
                ) : <span className="grid h-20 w-16 shrink-0 place-items-center rounded bg-mist text-xs text-muted">No photo</span>}
                <span className="min-w-0 flex-1">
                  <span className="flex flex-wrap items-center gap-2">
                    <StatusBadge status={p.status} />
                    <span className="text-xs text-muted">{dateTime(p.last_activity_at)}</span>
                  </span>
                  <span className="mt-1 block break-words font-semibold">{p.name}</span>
                  <span className="block break-all text-xs text-muted">{p.sku}{p.category ? `, ${p.category}` : ""} · {money(p.price)} · {p.image_count} photo{p.image_count === 1 ? "" : "s"}</span>
                  {p.feedback && (
                    <span className={`mt-1.5 block rounded px-2 py-1 text-sm ${p.status === "rejected" ? "bg-[#fdf0f4] text-rani-dark" : "bg-zari-light/60"}`}>
                      <strong>{p.status === "rejected" ? "Rejected" : "Changes requested"}:</strong> {p.feedback}
                    </span>
                  )}
                  {p.missing.length > 0 && !p.feedback && (
                    <span className="mt-1 block text-xs text-rani-dark">Missing: {p.missing.join("; ")}</span>
                  )}
                </span>
              </Link>
            </li>
          ))}
        </ul>
      )}
      {page < pages && (
        <button type="button" disabled={loading} onClick={() => { setLoading(true); setPage((n) => n + 1); }}
          className="mt-4 min-h-12 w-full rounded-md border border-line bg-white font-semibold disabled:opacity-50">
          {loading ? "Loading…" : "Show more"}
        </button>
      )}
    </div>
  );
}
