/** Types for the homepage CMS, business settings and collection pages. */

export const SECTION_KEYS = [
  "showroom", "promises", "whats_new", "banners", "shop_by_weave", "recent_photos", "wholesale",
  "our_picks", "shop_by_price", "story", "wedding", "how_buying", "instagram",
] as const;
export type SectionKey = (typeof SECTION_KEYS)[number];

export type SectionPublic = { key: string; title: string | null };
export type SectionAdmin = SectionPublic & { label: string; is_visible: boolean; position: number };

export type BannerPublic = {
  id: number; title: string; subtitle: string | null; link_path: string | null; link_label: string | null;
  image_url: string | null; thumb_url: string | null; image_width: number | null; image_height: number | null;
  image_alt: string | null;
};
export type BannerAdmin = BannerPublic & {
  starts_at: string | null; ends_at: string | null; is_active: boolean; position: number;
  status: "live" | "scheduled" | "ended" | "hidden"; created_at: string; updated_at: string;
};
export type InstagramPublic = {
  id: number; url: string; caption: string | null; thumb_url: string | null;
  image_width: number | null; image_height: number | null;
};
export type InstagramAdmin = InstagramPublic & { is_active: boolean; position: number; created_at: string; updated_at: string };

export type HomepagePublic = { sections: SectionPublic[]; banners: BannerPublic[]; instagram: InstagramPublic[] };
export type HomepageAdmin = { sections: SectionAdmin[]; banners: BannerAdmin[]; instagram: InstagramAdmin[] };

/** Used when the backend can't be reached: the default order, all visible. */
export const DEFAULT_HOMEPAGE: HomepagePublic = {
  sections: SECTION_KEYS.map((key) => ({ key, title: null })),
  banners: [],
  instagram: [],
};

export type SoldOutPolicy = "show" | "demote" | "hide";
export type SiteSettings = {
  store_name: string; whatsapp_number: string; phone: string | null; email: string | null; address: string | null;
  opening_hours: string | null; instagram_url: string | null; facebook_url: string | null; youtube_url: string | null;
  announcement_text: string | null; sold_out_policy: SoldOutPolicy; updated_at: string | null;
  updated_by: { id: number; full_name: string; email: string } | null;
};

export type Occasion = { slug: string; name: string; count: number; values?: string[] };
export type MaterialDetail = { id: number; name: string; slug: string; description: string | null; is_active: boolean; product_count: number };

export type SitemapEntry = { slug: string; last_modified: string | null; image?: string | null };
export type SitemapData = { products: SitemapEntry[]; categories: SitemapEntry[]; materials: SitemapEntry[]; occasions: SitemapEntry[] };

export function slugify(v: string) {
  return v.normalize("NFKD").replace(/[^\x00-\x7F]/g, "").replace(/[^a-zA-Z0-9]+/g, "-").replace(/^-+|-+$/g, "").toLowerCase() || "item";
}
