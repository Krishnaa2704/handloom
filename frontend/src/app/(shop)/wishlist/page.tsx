"use client";

import Link from "next/link";
import { useState } from "react";

import { EnquiryForm } from "@/components/shop/EnquiryForm";
import { WhatsAppButton } from "@/components/shop/WhatsAppButton";
import { mediaUrl } from "@/lib/api";
import { useCustomer } from "@/lib/customer-auth";
import { type EnquiryType, RETAIL_MAX_QTY, WHOLESALE_MAX_QTY } from "@/lib/enquiry";
import { money } from "@/lib/format";
import { useWishlist } from "@/lib/wishlist";

/** Saved sarees double as the enquiry basket: one enquiry covers the whole list. */
export default function WishlistPage() {
  const { items, remove } = useWishlist();
  const { status, sync } = useCustomer();
  const [type, setType] = useState<EnquiryType>("retail");
  const [qty, setQty] = useState<Record<number, number>>({});
  const wholesale = type === "wholesale";
  const max = wholesale ? WHOLESALE_MAX_QTY : RETAIL_MAX_QTY;
  const min = wholesale ? 10 : 1;
  const quantity = (id: number) => Math.min(max, Math.max(min, qty[id] ?? min));

  const enquiryItems = items.map((i) => ({ product_id: i.id, quantity: quantity(i.id) }));
  const pieces = enquiryItems.reduce((s, i) => s + i.quantity, 0);
  const total = items.reduce((s, i) => s + i.price * quantity(i.id), 0);

  return (
    <div className="mx-auto max-w-7xl px-4 pt-12">
      <h1 className="text-5xl sm:text-6xl">Wishlist and enquiry basket</h1>
      <p className="mt-3 text-sm text-muted" role="status">
        {status !== "signed_in" ? (
          <>Saved on this device. <Link href="/account" className="underline">Sign in</Link> to keep your list on every device (optional).</>
        ) : sync.state === "syncing" ? "Saving to your account…"
          : sync.state === "synced" ? "Saved to your account."
          : sync.state === "error" ? `Saved on this device only: ${sync.message ?? "couldn't reach your account"}. We'll try again.`
          : "Signed in."}
      </p>
      {items.length === 0 ? (
        <div className="mt-8 rounded-lg bg-mist p-10">
          <p className="display text-2xl">Nothing saved yet</p>
          <p className="mt-2 text-muted">Tap the heart on any saree to keep it here. Then send us one enquiry for all of them.</p>
          <Link href="/sarees" className="mt-6 inline-block rounded-md bg-ink px-6 py-3 font-semibold text-white">Browse sarees</Link>
        </div>
      ) : (
        <div className="mt-8 grid gap-12 lg:grid-cols-[1.3fr_1fr]">
          <div>
            <fieldset className="mb-4 inline-flex rounded-md border border-line p-1" aria-label="Enquiry type">
              {(["retail", "wholesale"] as const).map((t) => (
                <label key={t} className={`cursor-pointer rounded px-4 py-2 text-sm font-medium ${type === t ? "bg-ink text-white" : "text-ink hover:bg-mist"}`}>
                  <input type="radio" name="enquiry_type" value={t} checked={type === t} onChange={() => setType(t)} className="sr-only" />
                  {t === "retail" ? "For myself" : "Wholesale / bulk"}
                </label>
              ))}
            </fieldset>
            {wholesale && (
              <p className="mb-4 text-sm text-muted">
                Wholesale prices are quoted privately for your quantities (minimum {min} pieces per design). A quotation is not an
                order and does not reserve stock.
              </p>
            )}
            <ul className="divide-y divide-line border-y border-line">
              {items.map((i) => (
                <li key={i.id} className="flex items-center gap-4 py-4">
                  <Link href={`/sarees/${i.slug}`} className="shrink-0">
                    {i.thumb ? (
                      /* eslint-disable-next-line @next/next/no-img-element */
                      <img src={mediaUrl(i.thumb)!} alt="" className="h-28 w-21 rounded-t-[40%_12%] object-cover" />
                    ) : <div className="h-28 w-21 bg-mist" />}
                  </Link>
                  <div className="min-w-0 flex-1">
                    <Link href={`/sarees/${i.slug}`} className="font-medium hover:text-rani">{i.name}</Link>
                    <p className="font-semibold">{money(i.price)}{!wholesale && <span className="font-normal text-muted"> each</span>}</p>
                    <label className="mt-2 inline-flex items-center gap-2 text-sm">
                      <span className="text-muted">Quantity</span>
                      <input
                        type="number"
                        inputMode="numeric"
                        min={min}
                        max={max}
                        value={quantity(i.id)}
                        onChange={(e) => setQty({ ...qty, [i.id]: Number(e.target.value) || min })}
                        className="field-input w-24 py-1.5"
                      />
                    </label>
                  </div>
                  <button onClick={() => remove(i.id)} className="self-start text-sm text-muted underline underline-offset-4 hover:text-rani">Remove</button>
                </li>
              ))}
              <li className="flex justify-between py-4 font-semibold">
                <span>{items.length} {items.length === 1 ? "design" : "designs"}, {pieces} {pieces === 1 ? "piece" : "pieces"}</span>
                <span>{wholesale ? "Price on quotation" : money(total)}</span>
              </li>
            </ul>
          </div>
          <div className="space-y-6">
            <div className="rounded-lg bg-mist p-6">
              <h2 className="text-3xl">{wholesale ? "Ask for a wholesale quotation" : "Ask about these sarees"}</h2>
              <p className="mt-2 text-muted">One message covers everything on your list. Prices and availability are confirmed in our reply.</p>
              <WhatsAppButton className="mt-5" items={enquiryItems} enquiryType={type} label="Send list on WhatsApp" />
            </div>
            <div className="rounded-lg border border-line p-6">
              <p className="mb-3 font-semibold">Or send by email</p>
              <EnquiryForm key={type} compact items={enquiryItems} enquiryType={type} />
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
