import type { Metadata } from "next";

import { Catalog } from "@/components/shop/Catalog";
import { pageMetadata } from "@/lib/seo";
import { getFacets, getProducts } from "@/lib/server-data";

const KEYS = ["q", "category", "material", "color", "occasion", "availability", "min_price", "max_price", "featured", "photos_updated", "sort", "page"];
/** Filters that make a meaningful landing page on their own (one at a time). */
const LANDING_FILTERS = ["category", "material", "color", "occasion", "featured"];

type Search = Record<string, string | string[] | undefined>;
const param = (sp: Search, k: string) => (typeof sp[k] === "string" && sp[k] ? (sp[k] as string) : "");

function heading(sp: Search) {
  return param(sp, "q") ? "Search results" : param(sp, "featured") ? "Our picks" : param(sp, "photos_updated")
    ? "Recently updated photos" : param(sp, "sort") === "newest" ? "New arrivals" : "All sarees";
}

/**
 * Canonical URL keeps only one landing filter and the page number: tracking parameters, sort order and
 * deep filter combinations never become separate URLs. Search results and deep combinations are noindex.
 */
function catalogueSeo(sp: Search) {
  const filters = KEYS.filter((k) => k !== "page" && k !== "sort" && param(sp, k));
  const noindex = Boolean(param(sp, "q")) || filters.length > 1 || filters.some((k) => !LANDING_FILTERS.includes(k));
  const canonical = new URLSearchParams();
  if (!noindex && filters.length === 1) canonical.set(filters[0], param(sp, filters[0]));
  const page = Number(param(sp, "page"));
  if (!noindex && Number.isInteger(page) && page > 1) canonical.set("page", String(page));
  const query = canonical.toString();
  return { path: query ? `/sarees?${query}` : "/sarees", noindex };
}

export async function generateMetadata(props: PageProps<"/sarees">): Promise<Metadata> {
  const sp = await props.searchParams;
  const { path, noindex } = catalogueSeo(sp);
  return pageMetadata({
    title: heading(sp),
    description: "Handwoven sarees from India's weaving clusters: Kanjivaram, Banarasi, Mangalagiri, linen and more. Ask about any saree on WhatsApp or by email.",
    path,
    noindex,
  });
}

export default async function SareesPage(props: PageProps<"/sarees">) {
  const params = await props.searchParams;
  const query: Record<string, string> = { page_size: "12", sort: "featured" };
  for (const k of KEYS) {
    const v = params[k];
    if (typeof v === "string" && v) query[k] = v;
  }
  const [data, facets] = await Promise.all([getProducts(query), getFacets()]);
  return (
    <>
      <div className="mx-auto max-w-7xl px-4 pb-8 pt-12">
        <h1 className="text-5xl sm:text-6xl">{heading(params)}</h1>
      </div>
      <Catalog data={data} facets={facets} params={params} basePath="/sarees" />
    </>
  );
}
