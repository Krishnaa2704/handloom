import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";

import { Gallery } from "@/components/shop/Gallery";
import { ProductActions } from "@/components/shop/ProductActions";
import { ProductGrid } from "@/components/shop/ProductCard";
import { ApiError } from "@/lib/api";
import { getProduct, getRelated } from "@/lib/server-data";

async function load(slug: string) {
  try {
    return await getProduct(slug);
  } catch (err) {
    if (err instanceof ApiError && err.status === 404) notFound();
    throw err;
  }
}

export async function generateMetadata(props: PageProps<"/sarees/[slug]">): Promise<Metadata> {
  const { slug } = await props.params;
  try {
    const p = await getProduct(slug);
    return { title: p.name, description: p.short_description ?? undefined };
  } catch {
    return { title: "Saree" };
  }
}

export default async function ProductPage(props: PageProps<"/sarees/[slug]">) {
  const { slug } = await props.params;
  const p = await load(slug);
  const related = await getRelated(slug).catch(() => []);

  const specs: [string, string | null][] = [
    ["Weave", p.weave_type],
    ["Fabric", p.material?.name ?? null],
    ["Colour", [p.primary_color?.name, ...p.secondary_colors.map((c) => c.name)].filter(Boolean).join(", ") || null],
    ["Pattern", p.pattern],
    ["Border", p.border_type],
    ["Pallu", p.pallu_details],
    ["Zari", p.zari_details],
    ["Length", p.length_m ? `${p.length_m} m` : null],
    ["Width", p.width_m ? `${p.width_m} m` : null],
    ["Blouse piece", p.has_blouse_piece ? p.blouse_description ?? "Included" : "Not included"],
    ["Occasion", p.occasion],
    ["SKU", p.sku],
  ];

  return (
    <>
      <nav aria-label="Breadcrumb" className="mx-auto max-w-7xl px-4 pt-6 text-sm text-muted">
        <Link href="/sarees" className="hover:text-ink">Sarees</Link>
        {p.category && (
          <>
            {" / "}
            <Link href={`/collections/${p.category.slug}`} className="hover:text-ink">{p.category.name}</Link>
          </>
        )}
      </nav>
      <div className="mx-auto grid max-w-7xl gap-10 px-4 pt-6 lg:grid-cols-[1.1fr_0.9fr] lg:gap-16">
        <Gallery images={p.images} name={p.name} />
        <div>
          {p.handloom_verified && (
            <p className="mb-3 inline-flex items-center gap-2 rounded-full bg-zari-light/60 px-3 py-1 text-sm font-medium">
              <svg viewBox="0 0 20 20" className="h-4 w-4 text-parrot" aria-hidden="true"><path fill="currentColor" d="M8 13.2 4.8 10l-1.1 1.1L8 15.4l8.3-8.3-1.1-1.1z" /></svg>
              Handloom origin verified{p.region ? `: ${p.region}` : ""}
            </p>
          )}
          <h1 className="text-4xl sm:text-5xl">{p.name}</h1>
          {p.short_description && <p className="mt-3 text-lg text-muted">{p.short_description}</p>}
          <div className="mt-4"><ProductActions p={p} /></div>

          <section className="mt-10 border-t border-line pt-6">
            <h2 className="text-2xl">About this saree</h2>
            <div className="prose-saree mt-3 text-[1.05rem]">
              {(p.description ?? "").split(/\n{2,}/).map((para, i) => <p key={i}>{para}</p>)}
            </div>
            {p.artisan_info && <p className="mt-4 rounded-md bg-mist p-4"><strong>From the weaver: </strong>{p.artisan_info}</p>}
          </section>

          <section className="mt-8">
            <h2 className="text-2xl">Details</h2>
            <dl className="mt-3 divide-y divide-line border-y border-line">
              {specs.filter(([, v]) => v).map(([k, v]) => (
                <div key={k} className="grid grid-cols-[8rem_1fr] gap-4 py-2.5">
                  <dt className="text-muted">{k}</dt>
                  <dd>{v}</dd>
                </div>
              ))}
            </dl>
          </section>

          {p.care_instructions && (
            <section className="mt-8">
              <h2 className="text-2xl">Care</h2>
              <p className="mt-2">{p.care_instructions}</p>
            </section>
          )}
          {p.images.some((i) => i.is_ai) && (
            <p className="mt-8 rounded-md border border-line p-4 text-sm text-muted">
              Photos marked <strong className="text-ink">AI</strong> are model previews generated from our photograph of this saree.
              They were reviewed by our team, but colours can differ slightly. <Link href="/about#ai-previews" className="underline">How we use AI</Link>
            </p>
          )}
        </div>
      </div>

      {related.length > 0 && (
        <section className="mx-auto max-w-7xl px-4 pt-24">
          <h2 className="text-4xl">You may also like</h2>
          <div className="mt-8"><ProductGrid items={related} /></div>
        </section>
      )}
    </>
  );
}
