import type { Metadata } from "next";
import Link from "next/link";

import { Fragment } from "react";

import { ProductCard, ProductGrid } from "@/components/shop/ProductCard";
import { SectionHeading } from "@/components/shop/SectionHeading";
import { ShowroomHero } from "@/components/shop/ShowroomHero";
import { mediaUrl } from "@/lib/api";
import { DEFAULT_HOMEPAGE, type BannerPublic, type InstagramPublic } from "@/lib/cms";
import { pageMetadata } from "@/lib/seo";
import { getCategories, getHomepage, getProducts, getSite, safe } from "@/lib/server-data";
import type { Category, Page, ProductCard as Card } from "@/lib/types";

const EMPTY: Page<Card> = { items: [], total: 0, page: 1, page_size: 0, pages: 1 };

const PRICE_BANDS: { label: string; min?: number; max?: number }[] = [
  { label: "Under ₹5,000", max: 5000 },
  { label: "₹5,000 – ₹15,000", min: 5000, max: 15000 },
  { label: "₹15,000 – ₹30,000", min: 15000, max: 30000 },
  { label: "Above ₹30,000", min: 30000 },
];

const PROMISES = [
  ["Checked before listing", "Every photo, price and description is reviewed by our team."],
  ["Real photographs first", "AI model previews are always labelled and shown after real photos."],
  ["Ask before you buy", "Enquire by form or WhatsApp. We confirm availability in person."],
  ["Retail and wholesale", "Single sarees or bulk quantities for your shop, quoted privately."],
];

export async function generateMetadata(): Promise<Metadata> {
  const site = await safe(getSite(), null);
  const name = site?.store_name || "Handlooms";
  return pageMetadata({
    title: `${name} | Handwoven sarees from India's weaving towns`,
    absoluteTitle: true,
    siteName: name,
    path: "/",
    description:
      "Kanjivaram, Banarasi, Pochampally ikat, Jamdani and more. Every saree is checked before it is listed; enquire by form or WhatsApp.",
  });
}

export default async function Home() {
  const config = await safe(getHomepage(), DEFAULT_HOMEPAGE);
  const visible = new Set(config.sections.map((s) => s.key));
  const titles = Object.fromEntries(config.sections.map((s) => [s.key, s.title])) as Record<string, string | null>;
  const t = (key: string, fallback: string) => titles[key] || fallback;
  const needs = (...keys: string[]) => keys.some((k) => visible.has(k));

  // Fetch only what the visible sections use.
  const [featured, whatsNew, recentPhotos, wedding, categories, site] = await Promise.all([
    needs("showroom", "our_picks") ? safe(getProducts({ featured: true, sort: "featured", page_size: 7 }), EMPTY) : EMPTY,
    // Newly published sarees and sarees with newly approved photos, newest first.
    needs("showroom", "whats_new") ? safe(getProducts({ sort: "whats_new", page_size: 8 }), EMPTY) : EMPTY,
    needs("recent_photos") ? safe(getProducts({ photos_updated: true, sort: "recently_updated", page_size: 4 }), EMPTY) : EMPTY,
    needs("wedding") ? safe(getProducts({ occasion: "Wedding", sort: "price_desc", page_size: 4 }), EMPTY) : EMPTY,
    needs("shop_by_weave", "story") ? safe(getCategories(), [] as Category[]) : ([] as Category[]),
    needs("instagram") ? safe(getSite(), null) : null,
  ]);
  // The showroom displays the owner's featured sarees; without any, the newest.
  const showroom = featured.items.filter((p) => p.image).length >= 3 ? featured.items : whatsNew.items;
  const weaves = categories.filter((c) => c.product_count);

  const sections: Record<string, () => React.ReactNode> = {
    showroom: () => <ShowroomHero items={showroom} />,
    promises: () => (
      <>
        {/* Promises strip */}
        <section aria-label="Our promises" className="border-y border-zari/40 bg-mist">
          <ul className="mx-auto grid max-w-7xl gap-x-8 gap-y-4 px-4 py-6 sm:grid-cols-2 lg:grid-cols-4">
            {PROMISES.map(([t, d]) => (
              <li key={t} className="flex gap-3">
                <span aria-hidden="true" className="mt-2 h-2.5 w-2.5 shrink-0 rotate-45 bg-zari" />
                <div>
                  <p className="font-semibold text-rani-dark">{t}</p>
                  <p className="text-sm text-muted">{d}</p>
                </div>
              </li>
            ))}
          </ul>
        </section>
        </>
    ),
    whats_new: () => (
      <>
        {/* What's New: directly below the showroom so fresh stock is seen first */}
        <section className="mx-auto max-w-7xl px-4 pt-14" aria-labelledby="whats-new">
          <SectionHeading id="whats-new" title={t("whats_new", "What's new")} sub="Newly listed sarees and sarees with new photographs." href="/sarees?sort=newest" linkLabel="All new arrivals" />
          <div className="mt-8">
            {whatsNew.items.length ? (
              <ProductGrid items={whatsNew.items} />
            ) : (
              <p className="rounded-lg bg-mist p-6 text-center text-muted">New sarees will appear here as soon as they&rsquo;re published.</p>
            )}
          </div>
        </section>
        </>
    ),
    banners: () => <Banners banners={config.banners} title={titles.banners} />,
    shop_by_weave: () => (
      <>
        {/* Shop by weave: arch tiles */}
        {weaves.length > 0 && (
          <section className="mt-20 bg-mist py-14" aria-labelledby="by-weave">
            <div className="mx-auto max-w-7xl px-4">
              <SectionHeading id="by-weave" title={t("shop_by_weave", "Shop by weave")} href="/collections" linkLabel="All weaves" />
              <ul className="scrollbar-none mt-8 flex snap-x gap-5 overflow-x-auto pb-2">
                {weaves.map((c) => (
                  <li key={c.id} className="w-40 shrink-0 snap-start sm:w-48">
                    <Link href={`/collections/${c.slug}`} className="group block text-center">
                      <div className="rounded-t-full border border-zari/60 p-2">
                        <div className="arch aspect-[4/5] bg-paper">
                          {c.cover_url && (
                            /* eslint-disable-next-line @next/next/no-img-element */
                            <img src={mediaUrl(c.cover_url)!} alt="" loading="lazy" className="h-full w-full object-cover transition duration-500 group-hover:scale-105" />
                          )}
                        </div>
                      </div>
                      <p className="mt-3 font-semibold text-rani-dark group-hover:text-rani">{c.name}</p>
                      {c.region && <p className="text-sm text-muted">{c.region}</p>}
                    </Link>
                  </li>
                ))}
              </ul>
            </div>
          </section>
        )}
        </>
    ),
    recent_photos: () => (
      <>
        {recentPhotos.items.length > 0 && (
          <section className="mx-auto max-w-7xl px-4 pt-16" aria-labelledby="recent-photos">
            <SectionHeading
              id="recent-photos"
              title={t("recent_photos", "Recently updated photos")}
              sub="New photographs added to sarees already in the catalogue."
              href="/sarees?photos_updated=true&sort=recently_updated"
              linkLabel="See all"
            />
            <div className="mt-8"><ProductGrid items={recentPhotos.items} /></div>
          </section>
        )}
        </>
    ),
    wholesale: () => (
      <>
        {/* Wholesale call to action */}
        <section className="mx-auto mt-20 max-w-7xl px-4" aria-labelledby="wholesale">
          <div className="relative overflow-hidden rounded-2xl bg-ink px-6 py-12 text-center text-white sm:px-12">
            <div aria-hidden="true" className="absolute inset-0 opacity-20 [background-image:repeating-linear-gradient(45deg,rgba(232,212,156,.5)_0_1px,transparent_1px_26px),repeating-linear-gradient(-45deg,rgba(232,212,156,.5)_0_1px,transparent_1px_26px)]" />
            <div className="relative">
              <p className="text-sm font-semibold uppercase tracking-widest text-zari-light">For boutiques and resellers</p>
              <h2 id="wholesale" className="mt-2 text-3xl text-[#fdf3e2] sm:text-5xl">{t("wholesale", "Buying in bulk?")}</h2>
              <p className="mx-auto mt-3 max-w-2xl text-white/80">
                Save the designs you like, switch your basket to wholesale, set the quantity for each one and send a single
                enquiry. We reply with a private quotation; nothing is reserved until you confirm with us.
              </p>
              <div className="mt-6 flex flex-wrap justify-center gap-3">
                <Link href="/sarees" className="rounded-md bg-zari px-6 py-3 font-semibold text-ink hover:bg-zari-light">Choose designs</Link>
                <Link href="/wishlist" className="rounded-md border border-zari-light/60 px-6 py-3 font-semibold text-zari-light hover:border-zari-light">Open enquiry basket</Link>
              </div>
            </div>
          </div>
        </section>
        </>
    ),
    our_picks: () => (
      <>
        {/* Our picks */}
        {featured.items.length > 0 && (
          <section className="mx-auto max-w-7xl px-4 pt-20" aria-labelledby="our-picks">
            <SectionHeading id="our-picks" title={t("our_picks", "Our pick this month")} href="/sarees?featured=true" linkLabel="See all" />
            <div className="mt-8"><ProductGrid items={featured.items.slice(0, 4)} /></div>
          </section>
        )}
        </>
    ),
    shop_by_price: () => (
      <>
        {/* Shop by price */}
        <section className="mx-auto max-w-7xl px-4 pt-16" aria-labelledby="by-price">
          <SectionHeading id="by-price" title={t("shop_by_price", "Shop by price")} />
          <ul className="mt-6 grid grid-cols-2 gap-3 lg:grid-cols-4">
            {PRICE_BANDS.map((b) => (
              <li key={b.label}>
                <Link
                  href={`/sarees?${new URLSearchParams({ ...(b.min ? { min_price: String(b.min) } : {}), ...(b.max ? { max_price: String(b.max) } : {}) })}`}
                  className="block rounded-lg border border-zari/50 bg-paper px-4 py-5 text-center font-semibold text-rani-dark transition hover:border-rani hover:bg-mist"
                >
                  {b.label}
                </Link>
              </li>
            ))}
          </ul>
        </section>
        </>
    ),
    story: () => (
      <>
        {/* Story band */}
        <section className="mt-20 bg-ink text-white" aria-labelledby="story">
          <div className="mx-auto grid max-w-7xl gap-10 px-4 py-16 lg:grid-cols-[0.9fr_1.1fr]">
            <div>
              <p className="text-sm font-semibold uppercase tracking-widest text-zari-light">From the loom to you</p>
              <h2 id="story" className="mt-2 text-4xl text-[#fdf3e2] sm:text-5xl">{titles.story || <>Know what you&rsquo;re buying</>}</h2>
              <p className="mt-4 max-w-md text-white/80">
                Each weave builds colour and pattern on the loom in its own way. We name a weaving region only after we&rsquo;ve
                confirmed it, and every saree is checked by our team before it&rsquo;s listed.
              </p>
              <Link href="/about" className="mt-6 inline-block rounded-md border border-zari-light/60 px-5 py-2.5 font-semibold text-zari-light hover:border-zari-light">
                How we work
              </Link>
            </div>
            <dl className="grid gap-x-8 gap-y-6 sm:grid-cols-2">
              {weaves.slice(0, 6).map((c) => (
                <div key={c.id} className="border-t border-zari/40 pt-4">
                  <dt className="display text-2xl text-[#fdf3e2]">
                    <Link href={`/collections/${c.slug}`} className="hover:text-zari-light">{c.name}</Link>
                  </dt>
                  <dd className="mt-1 text-white/70">{c.description}</dd>
                </div>
              ))}
            </dl>
          </div>
        </section>
        </>
    ),
    wedding: () => (
      <>
        {wedding.items.length > 0 && (
          <section className="mx-auto max-w-7xl px-4 pt-20" aria-labelledby="wedding">
            <SectionHeading id="wedding" title={t("wedding", "For the wedding trunk")} sub="Heavy silks and zari borders, many woven to order. Ask early; some take a few weeks on the loom." href="/occasions/wedding" linkLabel="See wedding sarees" />
            <div className="mt-8 grid grid-cols-2 gap-x-4 gap-y-10 lg:grid-cols-4">
              {wedding.items.map((p) => <ProductCard key={p.id} p={p} />)}
            </div>
          </section>
        )}
        </>
    ),
    how_buying: () => (
      <>
        {/* Buying steps */}
        <section className="mx-auto max-w-7xl px-4 pt-20" aria-labelledby="how-buying">
          <SectionHeading id="how-buying" title={t("how_buying", "How buying works")} />
          <ol className="mt-8 grid gap-8 md:grid-cols-3">
            {[
              ["Save what you like", "Tap the heart on any saree. Your list stays on this device."],
              ["Send one enquiry", "By form or WhatsApp, retail or wholesale. You get a reference number."],
              ["We confirm the details", "Availability, blouse stitching, delivery and payment, agreed with a person."],
            ].map(([t, d], i) => (
              <li key={t} className="flex gap-4">
                <span className="display grid h-12 w-12 shrink-0 place-items-center rounded-full bg-ink text-2xl text-zari-light">{i + 1}</span>
                <div>
                  <p className="text-lg font-semibold text-rani-dark">{t}</p>
                  <p className="text-muted">{d}</p>
                </div>
              </li>
            ))}
          </ol>
        </section>
        </>
    ),
    instagram: () => <Instagram posts={config.instagram} profile={site?.instagram_url ?? null} title={titles.instagram} />,
  };

  return (
    <>
      {config.sections.map((s) => {
        const render = sections[s.key];
        // Unknown keys (e.g. a newer backend) are skipped: only registry sections ever render.
        return render ? <Fragment key={s.key}>{render()}</Fragment> : null;
      })}
    </>
  );
}

function Banners({ banners, title }: { banners: BannerPublic[]; title: string | null }) {
  if (!banners.length) return null;
  return (
    <section className="mx-auto max-w-7xl px-4 pt-16" aria-label={title || "Featured"}>
      {title && <SectionHeading title={title} />}
      <ul className={`grid gap-4 ${title ? "mt-8" : ""} ${banners.length > 1 ? "md:grid-cols-2" : ""}`}>
        {banners.map((b) => {
          const inner = (
            <div className="relative grid min-h-48 overflow-hidden rounded-2xl bg-ink text-white">
              {b.image_url && (
                /* eslint-disable-next-line @next/next/no-img-element */
                <img
                  src={mediaUrl(b.image_url)!}
                  srcSet={`${mediaUrl(b.thumb_url)} 640w, ${mediaUrl(b.image_url)} 2000w`}
                  sizes={banners.length > 1 ? "(min-width: 768px) 50vw, 100vw" : "100vw"}
                  alt={b.image_alt ?? ""}
                  loading="lazy"
                  width={b.image_width ?? undefined}
                  height={b.image_height ?? undefined}
                  className="absolute inset-0 h-full w-full object-cover opacity-60"
                />
              )}
              <div className="relative self-end p-6 sm:p-8">
                <h2 className="text-3xl text-[#fdf3e2] sm:text-4xl">{b.title}</h2>
                {b.subtitle && <p className="mt-2 max-w-xl whitespace-pre-line text-white/85">{b.subtitle}</p>}
                {b.link_path && (
                  <span className="mt-4 inline-block rounded-md bg-zari px-5 py-2.5 font-semibold text-ink">{b.link_label || "Explore"}</span>
                )}
              </div>
            </div>
          );
          return <li key={b.id}>{b.link_path ? <Link href={b.link_path} className="block">{inner}</Link> : inner}</li>;
        })}
      </ul>
    </section>
  );
}

/** Instagram links as plain cards. Nothing from Instagram is loaded until the visitor clicks. */
function Instagram({ posts, profile, title }: { posts: InstagramPublic[]; profile: string | null; title: string | null }) {
  if (!posts.length && !profile) return null;
  return (
    <section className="mx-auto max-w-7xl px-4 pt-20" aria-labelledby="instagram">
      <SectionHeading id="instagram" title={title || "On Instagram"} sub="Drapes, details and new arrivals. Opens Instagram in a new tab." />
      {posts.length > 0 && (
        <ul className="mt-8 grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-4">
          {posts.map((p) => (
            <li key={p.id}>
              <a href={p.url} target="_blank" rel="noopener noreferrer" className="group block">
                <div className="grid aspect-square place-items-center overflow-hidden rounded-lg bg-mist">
                  {p.thumb_url ? (
                    /* eslint-disable-next-line @next/next/no-img-element */
                    <img src={mediaUrl(p.thumb_url)!} alt="" loading="lazy" className="h-full w-full object-cover transition group-hover:scale-105" />
                  ) : (
                    <span className="px-4 text-center font-semibold text-rani-dark">View on Instagram</span>
                  )}
                </div>
                {p.caption && <p className="mt-2 line-clamp-2 text-sm text-muted group-hover:text-ink">{p.caption}</p>}
                <span className="sr-only">(opens Instagram)</span>
              </a>
            </li>
          ))}
        </ul>
      )}
      {profile && (
        <p className="mt-6 text-center">
          <a href={profile} target="_blank" rel="noopener noreferrer" className="font-medium text-rani underline underline-offset-4">Follow us on Instagram</a>
        </p>
      )}
    </section>
  );
}
