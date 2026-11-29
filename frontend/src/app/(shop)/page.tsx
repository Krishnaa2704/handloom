import Link from "next/link";

import { ProductCard, ProductGrid } from "@/components/shop/ProductCard";
import { WovenBorder } from "@/components/shop/WovenBorder";
import { mediaUrl } from "@/lib/api";
import { money } from "@/lib/format";
import { getCategories, getProducts, safe } from "@/lib/server-data";
import type { Page, ProductCard as Card } from "@/lib/types";

const EMPTY: Page<Card> = { items: [], total: 0, page: 1, page_size: 0, pages: 1 };

export default async function Home() {
  const [featured, whatsNew, recentPhotos, wedding, categories] = await Promise.all([
    getProducts({ featured: true, sort: "featured", page_size: 8 }),
    // Newly published sarees and sarees with newly approved photos, newest first.
    getProducts({ sort: "whats_new", page_size: 8 }),
    safe(getProducts({ photos_updated: true, sort: "recently_updated", page_size: 4 }), EMPTY),
    getProducts({ occasion: "Wedding", sort: "price_desc", page_size: 4 }),
    getCategories(),
  ]);
  const hero = featured.items[0] ?? whatsNew.items[0];
  const weaves = categories.filter((c) => c.product_count);

  return (
    <>
      {/* Hero: the loom */}
      <section className="relative overflow-hidden bg-ink text-white">
        <svg aria-hidden="true" className="absolute inset-0 h-full w-full" preserveAspectRatio="none">
          {Array.from({ length: 48 }, (_, i) => (
            <line
              key={i}
              className="loom-warp"
              style={{ animationDelay: `${i * 18}ms` }}
              x1={`${(i + 0.5) * (100 / 48)}%`}
              x2={`${(i + 0.5) * (100 / 48)}%`}
              y1="0"
              y2="100%"
              stroke={i % 6 === 0 ? "#b8913a" : "#2a3278"}
              strokeWidth={i % 6 === 0 ? 1.4 : 1}
              opacity={i % 6 === 0 ? 0.55 : 0.8}
            />
          ))}
          <rect className="loom-weft" x="0" y="72%" width="100%" height="3" fill="#c2185b" />
        </svg>
        <div className="relative mx-auto grid max-w-7xl items-center gap-10 px-4 py-8 md:grid-cols-[1.15fr_0.85fr] md:py-20">
          <div>
            <h1 className="text-[2.1rem] leading-[1.05] sm:text-6xl lg:text-[5.25rem]">
              Sarees woven by hand, from the towns that made them famous
            </h1>
            <p className="loom-reveal mt-4 hidden max-w-xl text-lg text-white/80 sm:mt-6 sm:block">
              Kanjivaram from Tamil Nadu, ikat from Pochampally, Jamdani from Bengal and more. We check every saree before
              it&rsquo;s listed, and you can ask us anything before you decide.
            </p>
            <div className="loom-reveal mt-5 flex flex-wrap gap-3 sm:mt-8">
              <Link href="/sarees" className="rounded-md bg-zari px-5 py-3 font-semibold text-ink hover:bg-zari-light sm:px-7 sm:py-3.5">
                Browse all sarees
              </Link>
              <Link href="/collections" className="rounded-md border border-white/40 px-5 py-3 font-semibold hover:border-white sm:px-7 sm:py-3.5">
                Choose by weave
              </Link>
            </div>
          </div>
          {hero && (
            <Link href={`/sarees/${hero.slug}`} className="loom-reveal group mx-auto hidden w-full max-w-sm md:block">
              <div className="arch aspect-[3/4] border-4 border-zari bg-neel">
                {hero.image && (
                  /* eslint-disable-next-line @next/next/no-img-element */
                  <img src={mediaUrl(hero.image.url)!} alt={hero.image.alt_text ?? hero.name} className="h-full w-full object-cover transition duration-700 group-hover:scale-105" />
                )}
              </div>
              <p className="mt-4 text-center text-white/90">
                {hero.name}
                <span className="block font-semibold text-zari-light">{money(hero.price)}</span>
              </p>
            </Link>
          )}
        </div>
        <WovenBorder />
      </section>

      {/* What's New: kept directly under the hero so fresh stock is visible on phones without scrolling far */}
      <section className="mx-auto max-w-7xl px-4 pt-8 md:pt-14" aria-labelledby="whats-new">
        <div className="flex items-end justify-between gap-4">
          <h2 id="whats-new" className="text-3xl sm:text-5xl">What&rsquo;s new</h2>
          <Link href="/sarees?sort=newest" className="shrink-0 font-medium text-rani underline underline-offset-4">All new arrivals</Link>
        </div>
        <div className="mt-6 md:mt-8">
          {whatsNew.items.length ? (
            <ProductGrid items={whatsNew.items} />
          ) : (
            <p className="rounded-lg bg-mist p-6 text-muted">New sarees will appear here as soon as they&rsquo;re published.</p>
          )}
        </div>
      </section>

      {recentPhotos.items.length > 0 && (
        <section className="mx-auto max-w-7xl px-4 pt-14" aria-labelledby="recent-photos">
          <div className="flex items-end justify-between gap-4">
            <div>
              <h2 id="recent-photos" className="text-3xl sm:text-5xl">Recently updated photos</h2>
              <p className="mt-2 text-muted">New photographs added to sarees already in the catalogue.</p>
            </div>
            <Link href="/sarees?photos_updated=true&sort=recently_updated" className="shrink-0 font-medium text-rani underline underline-offset-4">See all</Link>
          </div>
          <div className="mt-6 md:mt-8"><ProductGrid items={recentPhotos.items} /></div>
        </section>
      )}

      {/* Promises */}
      <section className="mt-16 border-y border-line">
        <ul className="mx-auto grid max-w-7xl gap-6 px-4 py-8 sm:grid-cols-2 lg:grid-cols-4">
          {[
            ["Checked before listing", "Our team reviews every photo, price and description."],
            ["Ask before you buy", "Enquire by form or WhatsApp; no checkout pressure."],
            ["Origin only when verified", "We name a weaving region only after we've confirmed it."],
            ["AI previews are labelled", "Model previews are marked and never replace real photos."],
          ].map(([t, d]) => (
            <li key={t} className="border-l-2 border-zari pl-4">
              <p className="font-semibold">{t}</p>
              <p className="text-muted">{d}</p>
            </li>
          ))}
        </ul>
      </section>

      {/* Weaves */}
      <section className="mx-auto max-w-7xl px-4 pt-16">
        <div className="flex items-end justify-between gap-4">
          <h2 className="text-4xl sm:text-5xl">Shop by weave</h2>
          <Link href="/collections" className="shrink-0 font-medium text-rani underline underline-offset-4">All weaves</Link>
        </div>
        <ul className="scrollbar-none mt-8 flex snap-x gap-5 overflow-x-auto pb-2">
          {weaves.map((c) => (
            <li key={c.id} className="w-44 shrink-0 snap-start sm:w-52">
              <Link href={`/collections/${c.slug}`} className="group block text-center">
                <div className="arch aspect-[4/5] bg-mist">
                  {c.cover_url && (
                    /* eslint-disable-next-line @next/next/no-img-element */
                    <img src={mediaUrl(c.cover_url)!} alt="" loading="lazy" className="h-full w-full object-cover transition duration-500 group-hover:scale-105" />
                  )}
                </div>
                <p className="mt-3 font-semibold group-hover:text-rani">{c.name}</p>
                <p className="text-sm text-muted">{c.region}</p>
              </Link>
            </li>
          ))}
        </ul>
      </section>

      <section className="mx-auto max-w-7xl px-4 pt-20">
        <div className="flex items-end justify-between gap-4">
          <h2 className="text-4xl sm:text-5xl">Our pick this month</h2>
          <Link href="/sarees?featured=true" className="shrink-0 font-medium text-rani underline underline-offset-4">See all</Link>
        </div>
        <div className="mt-8"><ProductGrid items={featured.items.slice(0, 8)} /></div>
      </section>

      {/* Editorial band */}
      <section className="mt-24 bg-mist">
        <div className="mx-auto grid max-w-7xl gap-10 px-4 py-16 lg:grid-cols-[0.8fr_1.2fr]">
          <div>
            <h2 className="text-4xl sm:text-5xl">Know what you&rsquo;re buying</h2>
            <p className="mt-4 max-w-md text-muted">
              Each weave has its own way of building colour and pattern on the loom. A quick guide to the ones in our catalogue.
            </p>
          </div>
          <dl className="grid gap-x-8 gap-y-6 sm:grid-cols-2">
            {weaves.slice(0, 6).map((c) => (
              <div key={c.id} className="border-t border-ink/15 pt-4">
                <dt className="display text-2xl">
                  <Link href={`/collections/${c.slug}`} className="hover:text-rani">{c.name}</Link>
                </dt>
                <dd className="mt-1 text-muted">{c.description}</dd>
              </div>
            ))}
          </dl>
        </div>
      </section>

      {wedding.items.length > 0 && (
        <section className="mx-auto max-w-7xl px-4 pt-20">
          <div className="grid gap-8 lg:grid-cols-[1fr_2fr]">
            <div className="flex flex-col justify-between rounded-lg bg-rani p-8 text-white">
              <div>
                <h2 className="text-4xl sm:text-5xl">For the wedding trunk</h2>
                <p className="mt-4 text-white/85">Heavy silks and zari borders, most of them woven to order. Ask early; some take a few weeks on the loom.</p>
              </div>
              <Link href="/sarees?occasion=Wedding" className="mt-8 self-start rounded-md bg-white px-6 py-3 font-semibold text-rani">
                See wedding sarees
              </Link>
            </div>
            <div className="grid grid-cols-2 gap-x-4 gap-y-10 lg:grid-cols-4">
              {wedding.items.map((p) => <ProductCard key={p.id} p={p} />)}
            </div>
          </div>
        </section>
      )}

      {/* Buying steps: a real sequence */}
      <section className="mx-auto max-w-7xl px-4 pt-24">
        <h2 className="text-4xl sm:text-5xl">How buying works</h2>
        <ol className="mt-8 grid gap-8 md:grid-cols-3">
          {[
            ["Save what you like", "Tap the heart on any saree. Your wishlist stays on this device."],
            ["Send us an enquiry", "Use the form or WhatsApp. We see exactly which sarees you picked."],
            ["We confirm the details", "Availability, blouse stitching, delivery date and payment, all agreed with a person."],
          ].map(([t, d], i) => (
            <li key={t} className="flex gap-4">
              <span className="display grid h-12 w-12 shrink-0 place-items-center rounded-full bg-ink text-2xl text-zari-light">{i + 1}</span>
              <div>
                <p className="text-lg font-semibold">{t}</p>
                <p className="text-muted">{d}</p>
              </div>
            </li>
          ))}
        </ol>
      </section>
    </>
  );
}
