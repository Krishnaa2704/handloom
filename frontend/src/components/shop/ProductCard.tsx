import Link from "next/link";

import { mediaUrl } from "@/lib/api";
import { availabilityStateLabel, discount, money } from "@/lib/format";
import type { ProductCard as Card } from "@/lib/types";

import { WishlistButton } from "./WishlistButton";

export function ProductCard({ p, priority = false }: { p: Card; priority?: boolean }) {
  const img = mediaUrl(p.image?.thumb_url);
  const hover = mediaUrl(p.hover_image?.thumb_url);
  const off = discount(p.price, p.compare_at_price);
  return (
    <article className="group relative">
      <Link href={`/sarees/${p.slug}`} className="block">
        <div className="relative aspect-[3/4] overflow-hidden rounded-t-[40%_12%] rounded-b-sm bg-mist">
          {img ? (
            /* eslint-disable-next-line @next/next/no-img-element */
            <img
              src={img}
              alt={p.image?.alt_text ?? p.name}
              loading={priority ? "eager" : "lazy"}
              className="h-full w-full object-cover transition duration-500 group-hover:scale-[1.03]"
            />
          ) : (
            <div className="grid h-full place-items-center text-sm text-muted">Photo coming soon</div>
          )}
          {hover && (
            /* eslint-disable-next-line @next/next/no-img-element */
            <img
              src={hover}
              alt=""
              aria-hidden="true"
              loading="lazy"
              className="absolute inset-0 h-full w-full object-cover opacity-0 transition duration-500 group-hover:opacity-100"
            />
          )}
          {p.hover_image?.is_ai && (
            <span className="absolute bottom-2 right-2 rounded bg-ink/85 px-2 py-0.5 text-xs text-white opacity-0 transition group-hover:opacity-100">
              AI model preview
            </span>
          )}
          {p.availability_state && (
            <span className={`absolute bottom-2 left-2 rounded px-2 py-0.5 text-xs font-medium ${p.availability_state === "sold_out" ? "bg-white text-muted" : p.availability_state === "available" ? "bg-white/90 text-parrot" : "bg-zari-light text-ink"}`}>
              {availabilityStateLabel[p.availability_state]}
            </span>
          )}
        </div>
        <div className="mt-3 space-y-0.5">
          <p className="text-sm text-muted">{p.category?.name}{p.material ? `, ${p.material.name}` : ""}</p>
          <h3 className="font-sans text-base font-medium leading-snug group-hover:text-rani">{p.name}</h3>
          <p className="flex items-baseline gap-2">
            <span className="font-semibold">{money(p.price)}</span>
            {off && (
              <>
                <s className="text-sm text-muted">{money(p.compare_at_price)}</s>
                <span className="text-sm font-medium text-parrot">{off}% off</span>
              </>
            )}
          </p>
        </div>
      </Link>
      <div className="absolute right-2 top-2">
        <WishlistButton item={{ id: p.id, slug: p.slug, name: p.name, price: p.price, thumb: p.image?.thumb_url ?? null }} />
      </div>
    </article>
  );
}

export function ProductGrid({ items, cols = 4 }: { items: Card[]; cols?: 3 | 4 }) {
  return (
    <div className={`grid grid-cols-2 gap-x-4 gap-y-10 md:grid-cols-3 ${cols === 4 ? "lg:grid-cols-4" : ""}`}>
      {items.map((p, i) => (
        <ProductCard key={p.id} p={p} priority={i < 4} />
      ))}
    </div>
  );
}
