import type { Metadata } from "next";
import { notFound } from "next/navigation";

import { Catalog } from "@/components/shop/Catalog";
import { WovenBorder } from "@/components/shop/WovenBorder";
import { ApiError } from "@/lib/api";
import { getCategory, getFacets, getProducts } from "@/lib/server-data";

async function loadCategory(slug: string) {
  try {
    return await getCategory(slug);
  } catch (err) {
    if (err instanceof ApiError && err.status === 404) notFound();
    throw err;
  }
}

export async function generateMetadata(props: PageProps<"/collections/[slug]">): Promise<Metadata> {
  const { slug } = await props.params;
  const c = await getCategory(slug).catch(() => null);
  return { title: c ? `${c.name} sarees` : "Weave", description: c?.description ?? undefined };
}

export default async function CollectionPage(props: PageProps<"/collections/[slug]">) {
  const { slug } = await props.params;
  const params = await props.searchParams;
  const category = await loadCategory(slug);
  const query: Record<string, string> = { page_size: "12", sort: "featured", category: slug };
  for (const k of ["material", "color", "occasion", "availability", "min_price", "max_price", "sort", "page"]) {
    const v = params[k];
    if (typeof v === "string" && v) query[k] = v;
  }
  const [data, facets] = await Promise.all([getProducts(query), getFacets()]);
  return (
    <>
      <section className="bg-ink text-white">
        <div className="mx-auto max-w-7xl px-4 py-12">
          <p className="font-medium text-zari-light">{category.region}</p>
          <h1 className="mt-1 text-5xl sm:text-6xl">{category.name}</h1>
          <p className="mt-3 max-w-2xl text-lg text-white/80">{category.description}</p>
        </div>
        <WovenBorder />
      </section>
      <div className="pt-10">
        <Catalog data={data} facets={facets} params={{ ...params, category: slug }} basePath={`/collections/${slug}`} lockCategory />
      </div>
    </>
  );
}
