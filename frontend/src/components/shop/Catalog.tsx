import Link from "next/link";
import { Suspense } from "react";

import type { Facets, Page, ProductCard } from "@/lib/types";

import { FilterPanel, SortSelect } from "./CatalogControls";
import { ProductGrid } from "./ProductCard";

type Params = Record<string, string | string[] | undefined>;

export function Catalog({
  data,
  facets,
  params,
  basePath,
  lockCategory = false,
}: {
  data: Page<ProductCard>;
  facets: Facets;
  params: Params;
  basePath: string;
  lockCategory?: boolean;
}) {
  const pageHref = (n: number) => {
    const sp = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => typeof v === "string" && k !== "page" && sp.set(k, v));
    if (n > 1) sp.set("page", String(n));
    return `${basePath}${sp.toString() ? `?${sp}` : ""}`;
  };
  const q = typeof params.q === "string" ? params.q : "";
  return (
    <div className="mx-auto grid max-w-7xl gap-10 px-4 lg:grid-cols-[250px_1fr]">
      <aside>
        <details className="group rounded-lg border border-line p-4 lg:hidden">
          <summary className="cursor-pointer font-semibold">Filters and price</summary>
          <div className="mt-3">
            <Suspense><FilterPanel facets={facets} lockCategory={lockCategory} /></Suspense>
          </div>
        </details>
        <div className="sticky top-32 hidden lg:block">
          <Suspense><FilterPanel facets={facets} lockCategory={lockCategory} /></Suspense>
        </div>
      </aside>
      <section aria-live="polite">
        <div className="mb-6 flex flex-wrap items-center justify-between gap-3">
          <p className="text-muted">
            {data.total === 1 ? "1 saree" : `${data.total} sarees`}
            {q && <> for “<span className="text-ink">{q}</span>”</>}
          </p>
          <Suspense><SortSelect /></Suspense>
        </div>
        {data.items.length === 0 ? (
          <div className="rounded-lg bg-mist p-10 text-center">
            <p className="display text-2xl">No sarees match these filters</p>
            <p className="mt-2 text-muted">Remove a filter or two, or tell us what you&rsquo;re looking for and we&rsquo;ll check with our weavers.</p>
            <div className="mt-5 flex justify-center gap-3">
              <Link href={basePath} className="rounded-md bg-ink px-5 py-2.5 font-medium text-white">Clear filters</Link>
              <Link href="/contact" className="rounded-md border border-ink/30 px-5 py-2.5 font-medium">Ask us</Link>
            </div>
          </div>
        ) : (
          <ProductGrid items={data.items} cols={3} />
        )}
        {data.pages > 1 && (
          <nav className="mt-12 flex flex-wrap items-center justify-center gap-2" aria-label="Pages">
            {data.page > 1 && <Link className="rounded-md border border-line px-4 py-2" href={pageHref(data.page - 1)}>Previous</Link>}
            {Array.from({ length: data.pages }, (_, n) => n + 1)
              .filter((n) => Math.abs(n - data.page) <= 2 || n === 1 || n === data.pages)
              .map((n) => (
                <Link key={n} href={pageHref(n)} aria-current={n === data.page ? "page" : undefined}
                  className={`grid h-10 min-w-10 place-items-center rounded-md px-3 ${n === data.page ? "bg-ink text-white" : "border border-line"}`}>
                  {n}
                </Link>
              ))}
            {data.page < data.pages && <Link className="rounded-md border border-line px-4 py-2" href={pageHref(data.page + 1)}>Next</Link>}
          </nav>
        )}
      </section>
    </div>
  );
}
