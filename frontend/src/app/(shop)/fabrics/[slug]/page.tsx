import type { Metadata } from "next";
import { notFound } from "next/navigation";

import { Catalog } from "@/components/shop/Catalog";
import { WovenBorder } from "@/components/shop/WovenBorder";
import { ApiError } from "@/lib/api";
import { breadcrumbLd, jsonLd, pageMetadata } from "@/lib/seo";
import { getFacets, getMaterial, getProducts, getSite, safe } from "@/lib/server-data";

async function load(slug: string) {
  try {
    return await getMaterial(slug);
  } catch (err) {
    if (err instanceof ApiError && err.status === 404) notFound();
    throw err;
  }
}

export async function generateMetadata(props: PageProps<"/fabrics/[slug]">): Promise<Metadata> {
  const { slug } = await props.params;
  const [m, site] = await Promise.all([load(slug), safe(getSite(), null)]);
  const page = Number((await props.searchParams).page) || 1;
  return pageMetadata({
    title: `${m.name} sarees`,
    description: m.description || `Handwoven ${m.name.toLowerCase()} sarees, each checked before it is listed. Enquire by form or WhatsApp.`,
    path: `/fabrics/${m.slug}${page > 1 ? `?page=${page}` : ""}`,
    siteName: site?.store_name,
  });
}

export default async function FabricPage(props: PageProps<"/fabrics/[slug]">) {
  const { slug } = await props.params;
  const params = await props.searchParams;
  const fabric = await load(slug);
  const query: Record<string, string> = { page_size: "12", sort: "featured" };
  for (const k of ["category", "color", "occasion", "availability", "min_price", "max_price", "sort", "page"]) {
    const v = params[k];
    if (typeof v === "string" && v) query[k] = v;
  }
  query.material = slug;
  const [data, facets] = await Promise.all([getProducts(query), getFacets()]);
  return (
    <>
      <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: jsonLd(breadcrumbLd([
        { name: "Home", path: "/" }, { name: "Sarees", path: "/sarees" }, { name: fabric.name, path: `/fabrics/${fabric.slug}` },
      ])) }} />
      <section className="bg-ink text-white">
        <div className="mx-auto max-w-7xl px-4 py-12">
          <p className="font-medium text-zari-light">Fabric</p>
          <h1 className="mt-1 text-5xl sm:text-6xl">{fabric.name}</h1>
          {fabric.description && <p className="mt-3 max-w-2xl text-lg text-white/80">{fabric.description}</p>}
        </div>
        <WovenBorder />
      </section>
      <div className="pt-10">
        <Catalog data={data} facets={{ ...facets, materials: [] }} params={{ ...params }} basePath={`/fabrics/${slug}`} />
      </div>
    </>
  );
}
