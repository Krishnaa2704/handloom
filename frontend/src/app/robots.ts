import type { MetadataRoute } from "next";
import { connection } from "next/server";

import { absoluteUrl } from "@/lib/seo";

/** Crawl everything public; keep staff, customer and API routes out, except product photos under /api/media/. */
export default async function robots(): Promise<MetadataRoute.Robots> {
  // Per request, so SITE_URL is read from the running server's environment, not the build machine's.
  await connection();
  return {
    rules: [
      {
        userAgent: "*",
        allow: ["/", "/api/media/"],
        disallow: ["/admin", "/account", "/wishlist", "/api/"],
      },
    ],
    sitemap: absoluteUrl("/sitemap.xml"),
  };
}
