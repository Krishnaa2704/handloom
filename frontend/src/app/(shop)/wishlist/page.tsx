"use client";

import Link from "next/link";

import { EnquiryForm } from "@/components/shop/EnquiryForm";
import { WhatsAppButton } from "@/components/shop/WhatsAppButton";
import { mediaUrl } from "@/lib/api";
import { money } from "@/lib/format";
import { useWishlist } from "@/lib/wishlist";

export default function WishlistPage() {
  const { items, remove } = useWishlist();
  const enquiryItems = items.map((i) => ({ product_id: i.id }));
  const total = items.reduce((s, i) => s + i.price, 0);
  return (
    <div className="mx-auto max-w-7xl px-4 pt-12">
      <h1 className="text-5xl sm:text-6xl">Your wishlist</h1>
      {items.length === 0 ? (
        <div className="mt-8 rounded-lg bg-mist p-10">
          <p className="display text-2xl">Nothing saved yet</p>
          <p className="mt-2 text-muted">Tap the heart on any saree to keep it here. Then send us one enquiry for all of them.</p>
          <Link href="/sarees" className="mt-6 inline-block rounded-md bg-ink px-6 py-3 font-semibold text-white">Browse sarees</Link>
        </div>
      ) : (
        <div className="mt-10 grid gap-12 lg:grid-cols-[1.3fr_1fr]">
          <ul className="divide-y divide-line border-y border-line">
            {items.map((i) => (
              <li key={i.id} className="flex items-center gap-4 py-4">
                <Link href={`/sarees/${i.slug}`} className="shrink-0">
                  {i.thumb ? (
                    /* eslint-disable-next-line @next/next/no-img-element */
                    <img src={mediaUrl(i.thumb)!} alt="" className="h-28 w-21 rounded-t-[40%_12%] object-cover" />
                  ) : <div className="h-28 w-21 bg-mist" />}
                </Link>
                <div className="flex-1">
                  <Link href={`/sarees/${i.slug}`} className="font-medium hover:text-rani">{i.name}</Link>
                  <p className="font-semibold">{money(i.price)}</p>
                </div>
                <button onClick={() => remove(i.id)} className="text-sm text-muted underline underline-offset-4 hover:text-rani">Remove</button>
              </li>
            ))}
            <li className="flex justify-between py-4 font-semibold"><span>{items.length} sarees</span><span>{money(total)}</span></li>
          </ul>
          <div className="space-y-6">
            <div className="rounded-lg bg-mist p-6">
              <h2 className="text-3xl">Ask about these sarees</h2>
              <p className="mt-2 text-muted">One message covers everything on your list. Prices and availability are confirmed in our reply.</p>
              <WhatsAppButton className="mt-5" items={enquiryItems} label="Send list on WhatsApp" />
            </div>
            <div className="rounded-lg border border-line p-6">
              <p className="mb-3 font-semibold">Or send by email</p>
              <EnquiryForm compact items={enquiryItems} />
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
