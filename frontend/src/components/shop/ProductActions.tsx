"use client";

import { useState } from "react";

import { availabilityLabel, availabilityStateLabel, discount, money } from "@/lib/format";
import type { ProductDetail } from "@/lib/types";

import { EnquiryForm } from "./EnquiryForm";
import { WhatsAppButton } from "./WhatsAppButton";
import { WishlistButton } from "./WishlistButton";

export function ProductActions({ p }: { p: ProductDetail }) {
  const [variantId, setVariantId] = useState<number | null>(p.variants[0]?.id ?? null);
  const [showForm, setShowForm] = useState(false);
  const variant = p.variants.find((v) => v.id === variantId) ?? null;
  const price = variant?.price ?? p.price;
  const availability = variant?.availability ?? p.availability;
  const stateKey = variant?.availability_state ?? p.availability_state ?? "confirm";
  const soldOut = stateKey === "sold_out";
  const items = [{ product_id: p.id, variant_id: variantId }];
  const off = price === p.price ? discount(p.price, p.compare_at_price) : null;

  return (
    <div className="space-y-5">
      <div>
        <p className="flex flex-wrap items-baseline gap-3">
          <span className="text-3xl font-semibold">{money(price)}</span>
          {off && (
            <>
              <s className="text-muted">{money(p.compare_at_price)}</s>
              <span className="font-semibold text-parrot">{off}% off</span>
            </>
          )}
        </p>
        <p className="text-sm text-muted">Inclusive of taxes. Final price confirmed when we reply.</p>
      </div>
      <p data-testid="availability" className={`inline-flex items-center gap-2 font-medium ${soldOut ? "text-muted" : "text-parrot"}`}>
        <span className={`h-2 w-2 rounded-full ${soldOut ? "bg-muted" : "bg-parrot"}`} />
        {availabilityStateLabel[stateKey]}
        {availability === "made_to_order" && `, ${availabilityLabel.made_to_order.toLowerCase()}`}
      </p>

      {p.variants.length > 0 && (
        <fieldset>
          <legend className="mb-2 font-medium">Blouse option</legend>
          <div className="flex flex-wrap gap-2">
            {p.variants.map((v) => (
              <label key={v.id} className={`cursor-pointer rounded-md border px-4 py-2 ${v.id === variantId ? "border-ink bg-mist" : "border-line hover:border-ink/40"}`}>
                <input type="radio" name="variant" className="sr-only" checked={v.id === variantId} onChange={() => setVariantId(v.id)} />
                <span className="block text-sm font-medium">{v.name}</span>
                <span className="text-xs text-muted">{money(v.price)}, {(availabilityStateLabel[v.availability_state ?? "confirm"]).toLowerCase()}</span>
              </label>
            ))}
          </div>
        </fieldset>
      )}

      <div className="grid gap-3 sm:grid-cols-2">
        <WhatsAppButton items={items} />
        <button
          type="button"
          onClick={() => setShowForm((v) => !v)}
          aria-expanded={showForm}
          className="rounded-md bg-ink px-6 py-3 font-semibold text-white hover:bg-neel"
        >
          Enquire by email
        </button>
      </div>
      <WishlistButton
        variant="full"
        item={{ id: p.id, slug: p.slug, name: p.name, price: p.price, thumb: p.image?.thumb_url ?? null }}
      />
      {showForm && (
        <div className="rounded-lg border border-line p-5">
          <EnquiryForm compact items={items} intro={`Ask about ${p.name}${variant ? ` (${variant.name})` : ""}.`} />
        </div>
      )}
      <p className="text-sm text-muted">
        There&rsquo;s no online checkout. Tell us what you like and we&rsquo;ll confirm availability, delivery and payment options personally.
      </p>
    </div>
  );
}
