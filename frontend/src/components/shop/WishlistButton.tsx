"use client";

import { useWishlist, type WishItem } from "@/lib/wishlist";

export function Heart({ filled }: { filled: boolean }) {
  return (
    <svg viewBox="0 0 24 24" className="h-5 w-5" aria-hidden="true">
      <path
        d="M12 20s-7-4.4-7-10a4 4 0 0 1 7-2.6A4 4 0 0 1 19 10c0 5.6-7 10-7 10z"
        fill={filled ? "currentColor" : "none"}
        stroke="currentColor"
        strokeWidth="1.8"
        strokeLinejoin="round"
      />
    </svg>
  );
}

export function WishlistButton({ item, variant = "icon" }: { item: WishItem; variant?: "icon" | "full" }) {
  const { has, toggle } = useWishlist();
  const saved = has(item.id);
  if (variant === "full") {
    return (
      <button
        type="button"
        onClick={() => toggle(item)}
        aria-pressed={saved}
        className="inline-flex items-center justify-center gap-2 rounded-md border border-ink/25 px-5 py-3 font-medium hover:border-ink"
      >
        <span className={saved ? "text-rani" : ""}><Heart filled={saved} /></span>
        {saved ? "Saved to wishlist" : "Save to wishlist"}
      </button>
    );
  }
  return (
    <button
      type="button"
      onClick={(e) => {
        e.preventDefault();
        toggle(item);
      }}
      aria-pressed={saved}
      aria-label={saved ? `Remove ${item.name} from wishlist` : `Save ${item.name} to wishlist`}
      className={`grid h-10 w-10 place-items-center rounded-full bg-white/90 shadow-sm backdrop-blur transition hover:scale-105 ${saved ? "text-rani" : "text-ink"}`}
    >
      <Heart filled={saved} />
    </button>
  );
}
