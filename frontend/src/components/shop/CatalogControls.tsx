"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useState, useTransition } from "react";

import { availabilityLabel, money } from "@/lib/format";
import type { Facets } from "@/lib/types";

const SORTS: [string, string][] = [
  ["featured", "Featured"],
  ["newest", "New arrivals"],
  ["recently_updated", "Recently updated photos"],
  ["price_asc", "Price: low to high"],
  ["price_desc", "Price: high to low"],
];

function useParamUpdater() {
  const router = useRouter();
  const pathname = usePathname();
  const params = useSearchParams();
  const [pending, start] = useTransition();
  const update = (changes: Record<string, string | null>) => {
    const next = new URLSearchParams(params.toString());
    for (const [k, v] of Object.entries(changes)) {
      if (v) next.set(k, v);
      else next.delete(k);
    }
    next.delete("page");
    start(() => router.push(`${pathname}${next.toString() ? `?${next}` : ""}`, { scroll: false }));
  };
  return { params, update, pending };
}

export function SortSelect() {
  const { params, update } = useParamUpdater();
  return (
    <label className="flex items-center gap-2 text-sm">
      <span className="text-muted">Sort</span>
      <select
        value={params.get("sort") ?? "featured"}
        onChange={(e) => update({ sort: e.target.value })}
        className="rounded-md border border-line bg-white px-3 py-2"
      >
        {SORTS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
      </select>
    </label>
  );
}

export function FilterPanel({ facets, lockCategory = false }: { facets: Facets; lockCategory?: boolean }) {
  const { params, update, pending } = useParamUpdater();
  const [minP, setMinP] = useState(params.get("min_price") ?? "");
  const [maxP, setMaxP] = useState(params.get("max_price") ?? "");
  const list = (k: string) => (params.get(k) ?? "").split(",").filter(Boolean);
  const toggle = (k: string, v: string) => {
    const cur = list(k);
    const next = cur.includes(v) ? cur.filter((x) => x !== v) : [...cur, v];
    update({ [k]: next.join(",") || null });
  };
  const active = ["category", "material", "color", "occasion", "availability", "min_price", "max_price", "q"]
    .filter((k) => !(lockCategory && k === "category"))
    .some((k) => params.get(k));

  const group = (title: string, k: string, items: { slug: string; name: string; count: number }[]) => (
    <fieldset className="border-t border-line py-4">
      <legend className="sr-only">{title}</legend>
      <p aria-hidden="true" className="mb-2 font-semibold">{title}</p>
      <ul className="space-y-1">
        {items.map((it) => (
          <li key={it.slug}>
            <label className="flex cursor-pointer items-center gap-2 py-0.5">
              <input type="checkbox" className="h-4 w-4 accent-rani" checked={list(k).includes(it.slug)} onChange={() => toggle(k, it.slug)} />
              <span className="flex-1">{it.name}</span>
              <span className="text-sm text-muted">{it.count}</span>
            </label>
          </li>
        ))}
      </ul>
    </fieldset>
  );

  return (
    <div className={pending ? "opacity-60 transition" : "transition"} aria-busy={pending}>
      <div className="flex items-center justify-between pb-3">
        <p className="font-semibold">Filter</p>
        {active && (
          <button
            className="text-sm text-rani underline underline-offset-4"
            onClick={() => {
              setMinP("");
              setMaxP("");
              update({ category: lockCategory ? params.get("category") : null, material: null, color: null, occasion: null, availability: null, min_price: null, max_price: null, q: null });
            }}
          >
            Clear all
          </button>
        )}
      </div>
      {!lockCategory && group("Weave", "category", facets.categories)}
      {group("Fabric", "material", facets.materials)}
      <fieldset className="border-t border-line py-4">
        <legend className="sr-only">Colour</legend>
        <p aria-hidden="true" className="mb-3 font-semibold">Colour</p>
        <div className="flex flex-wrap gap-2">
          {facets.colors.map((c) => {
            const on = list("color").includes(c.slug);
            return (
              <button
                key={c.slug}
                type="button"
                title={`${c.name} (${c.count})`}
                aria-label={`${c.name}, ${c.count} sarees`}
                aria-pressed={on}
                onClick={() => toggle("color", c.slug)}
                className={`h-8 w-8 rounded-full border border-black/10 ${on ? "ring-2 ring-rani ring-offset-2" : ""}`}
                style={{ background: c.hex ?? "#ccc" }}
              />
            );
          })}
        </div>
      </fieldset>
      {group("Occasion", "occasion", facets.occasions)}
      <fieldset className="border-t border-line py-4">
        <legend className="sr-only">Availability</legend>
        <p aria-hidden="true" className="mb-2 font-semibold">Availability</p>
        {(["in_stock", "made_to_order"] as const).map((a) => (
          <label key={a} className="flex cursor-pointer items-center gap-2 py-0.5">
            <input type="checkbox" className="h-4 w-4 accent-rani" checked={list("availability").includes(a)} onChange={() => toggle("availability", a)} />
            {availabilityLabel[a]}
          </label>
        ))}
      </fieldset>
      <form
        className="border-t border-line py-4"
        onSubmit={(e) => {
          e.preventDefault();
          update({ min_price: minP || null, max_price: maxP || null });
        }}
      >
        <p className="mb-2 font-semibold">Price</p>
        <p className="mb-2 text-sm text-muted">{money(facets.price_min)} to {money(facets.price_max)}</p>
        <div className="flex items-center gap-2">
          <input aria-label="Minimum price" inputMode="numeric" value={minP} onChange={(e) => setMinP(e.target.value.replace(/\D/g, ""))} placeholder="Min" className="field-input" />
          <span aria-hidden="true">–</span>
          <input aria-label="Maximum price" inputMode="numeric" value={maxP} onChange={(e) => setMaxP(e.target.value.replace(/\D/g, ""))} placeholder="Max" className="field-input" />
        </div>
        <button className="mt-2 w-full rounded-md border border-ink/30 py-2 text-sm font-medium hover:border-ink">Apply price</button>
      </form>
    </div>
  );
}
