import type { Metadata } from "next";
import { notFound } from "next/navigation";

import { Catalog } from "@/components/shop/Catalog";
import { WovenBorder } from "@/components/shop/WovenBorder";
import { ApiError } from "@/lib/api";
import { breadcrumbLd, jsonLd, pageMetadata } from "@/lib/seo";
import { getFacets, getOccasion, getProducts, getSite, safe } from "@/lib/server-data";

async function load(slug: string) {
  try {
    return await getOccasion(slug);
  } catch (err) {
    if (err instanceof ApiError && err.status === 404) notFound();
    throw err;
  }
}

export async function generateMetadata(props: PageProps<"/occasions/[slug]">): Promise<Metadata> {
  const { slug } = await props.params;
  const [o, site] = await Promise.all([load(slug), safe(getSite(), null)]);
  const page = Number((await props.searchParams).page) || 1;
  return pageMetadata({
    title: `Sarees for ${o.name.toLowerCase()}`,
    description: `Handwoven sarees for ${o.name.toLowerCase()}: ${o.count} ${o.count === 1 ? "design" : "designs"}, each checked before it is listed. Enquire by form or WhatsApp.`,
    path: `/occasions/${o.slug}${page > 1 ? `?page=${page}` : ""}`,
    siteName: site?.store_name,
  });
}

export default async function OccasionPage(props: PageProps<"/occasions/[slug]">) {
  const { slug } = await props.params;
  const params = await props.searchParams;
  const occasion = await load(slug);
  const query: Record<string, string> = { page_size: "12", sort: "featured" };
  for (const k of ["category", "material", "color", "availability", "min_price", "max_price", "sort", "page"]) {
    const v = params[k];
    if (typeof v === "string" && v) query[k] = v;
  }
  query.occasion = (occasion.values?.length ? occasion.values : [occasion.name]).join(",");
  const [data, facets] = await Promise.all([getProducts(query), getFacets()]);
  return (
    <>
      <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: jsonLd(breadcrumbLd([
        { name: "Home", path: "/" }, { name: "Sarees", path: "/sarees" }, { name: occasion.name, path: `/occasions/${occasion.slug}` },
      ])) }} />
      <section className="bg-ink text-white">
        <div className="mx-auto max-w-7xl px-4 py-12">
          <p className="font-medium text-zari-light">Occasion</p>
          <h1 className="mt-1 text-5xl sm:text-6xl">{occasion.name}</h1>
        </div>
        <WovenBorder />
      </section>
      <div className="pt-10">
        <Catalog data={data} facets={{ ...facets, occasions: [] }} params={{ ...params }} basePath={`/occasions/${slug}`} />
      </div>
    </>
  );
}
