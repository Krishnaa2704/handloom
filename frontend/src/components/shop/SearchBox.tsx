"use client";

import { useRouter } from "next/navigation";
import { useEffect, useId, useState } from "react";

import { api, mediaUrl } from "@/lib/api";
import { money } from "@/lib/format";
import type { Suggestion } from "@/lib/types";

export function SearchBox({ onDone }: { onDone?: () => void }) {
  const router = useRouter();
  const listId = useId();
  const [q, setQ] = useState("");
  const [items, setItems] = useState<Suggestion[]>([]);
  const [open, setOpen] = useState(false);

  useEffect(() => {
    const term = q.trim();
    if (term.length < 2) return;
    const ctrl = new AbortController();
    const t = setTimeout(() => {
      api<Suggestion[]>(`/products/suggest?q=${encodeURIComponent(term)}`, { signal: ctrl.signal })
        .then(setItems)
        .catch(() => undefined);
    }, 200);
    return () => {
      clearTimeout(t);
      ctrl.abort();
    };
  }, [q]);

  const visible = open && q.trim().length >= 2;

  function go(path: string) {
    setOpen(false);
    onDone?.();
    router.push(path);
  }

  return (
    <form
      role="search"
      className="relative"
      onSubmit={(e) => {
        e.preventDefault();
        if (q.trim()) go(`/sarees?q=${encodeURIComponent(q.trim())}`);
      }}
    >
      <label className="sr-only" htmlFor={`${listId}-input`}>Search sarees</label>
      <input
        id={`${listId}-input`}
        value={q}
        onChange={(e) => {
          setQ(e.target.value);
          setOpen(true);
        }}
        onFocus={() => setOpen(true)}
        onBlur={() => setTimeout(() => setOpen(false), 150)}
        placeholder="Search Kanjivaram, ikat, maroon…"
        autoComplete="off"
        aria-controls={listId}
        aria-expanded={visible}
        role="combobox"
        className="w-full rounded-full border border-line bg-mist py-2 pl-4 pr-10 text-[0.95rem] placeholder:text-muted focus:border-neel focus:bg-white focus:outline-none"
      />
      <button type="submit" aria-label="Search" className="absolute right-1 top-1/2 grid h-8 w-8 -translate-y-1/2 place-items-center rounded-full text-ink hover:bg-white">
        <svg viewBox="0 0 24 24" className="h-4 w-4" aria-hidden="true"><circle cx="11" cy="11" r="7" fill="none" stroke="currentColor" strokeWidth="2" /><path d="m20 20-4-4" stroke="currentColor" strokeWidth="2" strokeLinecap="round" /></svg>
      </button>
      {visible && (
        <ul id={listId} role="listbox" className="absolute left-0 right-0 top-full z-40 mt-2 overflow-hidden rounded-lg border border-line bg-white shadow-xl">
          {items.length === 0 && <li className="px-4 py-3 text-sm text-muted">Press Enter to search for “{q.trim()}”</li>}
          {items.map((s) => (
            <li key={s.slug} role="option" aria-selected="false">
              <button type="button" onMouseDown={() => go(`/sarees/${s.slug}`)} className="flex w-full items-center gap-3 px-3 py-2 text-left hover:bg-mist">
                {s.thumb_url && (
                  /* eslint-disable-next-line @next/next/no-img-element */
                  <img src={mediaUrl(s.thumb_url)!} alt="" className="h-12 w-9 rounded-sm object-cover" />
                )}
                <span className="flex-1">
                  <span className="block text-sm font-medium leading-tight">{s.name}</span>
                  <span className="text-xs text-muted">{s.category}</span>
                </span>
                <span className="text-sm">{money(s.price)}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </form>
  );
}
