import type { Metadata } from "next";

import { Catalog } from "@/components/shop/Catalog";
import { getFacets, getProducts } from "@/lib/server-data";

export const metadata: Metadata = { title: "All sarees" };

const KEYS = ["q", "category", "material", "color", "occasion", "availability", "min_price", "max_price", "featured", "photos_updated", "sort", "page"];

export default async function SareesPage(props: PageProps<"/sarees">) {
  const params = await props.searchParams;
  const query: Record<string, string> = { page_size: "12", sort: "featured" };
  for (const k of KEYS) {
    const v = params[k];
    if (typeof v === "string" && v) query[k] = v;
  }
  const [data, facets] = await Promise.all([getProducts(query), getFacets()]);
  const q = typeof params.q === "string" ? params.q : "";
  return (
    <>
      <div className="mx-auto max-w-7xl px-4 pb-8 pt-12">
        <h1 className="text-5xl sm:text-6xl">{q ? "Search results" : params.featured ? "Our picks" : params.photos_updated ? "Recently updated photos" : params.sort === "newest" ? "New arrivals" : "All sarees"}</h1>
      </div>
      <Catalog data={data} facets={facets} params={params} basePath="/sarees" />
    </>
  );
}
