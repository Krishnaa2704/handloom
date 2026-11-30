import type { MetadataRoute } from "next";
import { connection } from "next/server";

import type { SitemapEntry } from "@/lib/cms";
import { absoluteMedia, absoluteUrl } from "@/lib/seo";
import { getSitemapData, safe } from "@/lib/server-data";

/** Pages that exist whatever is in the catalogue. Account, wishlist and search pages are left out on purpose. */
const STATIC_PAGES: { path: string; priority: number; changeFrequency: "daily" | "weekly" | "monthly" }[] = [
  { path: "/", priority: 1, changeFrequency: "daily" },
  { path: "/sarees", priority: 0.9, changeFrequency: "daily" },
  { path: "/collections", priority: 0.8, changeFrequency: "weekly" },
  { path: "/about", priority: 0.5, changeFrequency: "monthly" },
  { path: "/contact", priority: 0.5, changeFrequency: "monthly" },
  { path: "/enquiry-policy", priority: 0.3, changeFrequency: "monthly" },
  { path: "/privacy", priority: 0.3, changeFrequency: "monthly" },
  { path: "/terms", priority: 0.3, changeFrequency: "monthly" },
];

function date(value: string | null | undefined) {
  if (!value) return undefined;
  const d = new Date(value);
  return Number.isNaN(d.getTime()) ? undefined : d;
}

/**
 * sitemap.xml from the backend's GET /sitemap feed (published products and non-empty collections).
 * Rendered per request so newly published sarees appear at once. If the API is unreachable the
 * static pages are still served rather than an error.
 */
export default async function sitemap(): Promise<MetadataRoute.Sitemap> {
  await connection();
  const data = await safe(getSitemapData(), null);
  const pages: MetadataRoute.Sitemap = STATIC_PAGES.map((p) => ({
    url: absoluteUrl(p.path), changeFrequency: p.changeFrequency, priority: p.priority,
  }));
  if (!data) return pages;

  const group = (entries: SitemapEntry[], prefix: string, priority: number): MetadataRoute.Sitemap =>
    entries.map((e) => ({
      url: absoluteUrl(`${prefix}/${encodeURIComponent(e.slug)}`),
      lastModified: date(e.last_modified),
      changeFrequency: "weekly",
      priority,
    }));

  return [
    ...pages,
    ...group(data.categories, "/collections", 0.7),
    ...group(data.materials, "/fabrics", 0.6),
    ...group(data.occasions, "/occasions", 0.6),
    ...data.products.map((e) => {
      const image = absoluteMedia(e.image);
      return {
        url: absoluteUrl(`/sarees/${encodeURIComponent(e.slug)}`),
        lastModified: date(e.last_modified),
        changeFrequency: "weekly" as const,
        priority: 0.8,
        ...(image ? { images: [image] } : {}),
      };
    }),
  ];
}
