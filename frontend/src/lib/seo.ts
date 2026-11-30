import type { Metadata } from "next";

/** Public origin used for canonical URLs, Open Graph and the sitemap. Set SITE_URL in production. */
export const SITE_URL = (process.env.SITE_URL ?? "http://localhost:3000").replace(/\/+$/, "");

export function absoluteUrl(path: string) {
  return `${SITE_URL}${path.startsWith("/") ? path : `/${path}`}`;
}

/** API media path ("/media/abc.jpg") to an absolute public URL through the /api proxy. */
export function absoluteMedia(path: string | null | undefined) {
  return path ? absoluteUrl(`/api${path}`) : null;
}

type PageMeta = {
  title: string;
  description?: string | null;
  path: string;
  images?: { url: string; alt?: string; width?: number; height?: number }[];
  noindex?: boolean;
  absoluteTitle?: boolean;
  siteName?: string;
};

/** Full metadata for one page. Open Graph is rebuilt per page because Next.js merges it shallowly. */
export function pageMetadata({ title, description, path, images, noindex, absoluteTitle, siteName = "Handlooms" }: PageMeta): Metadata {
  const desc = description?.slice(0, 300) ?? undefined;
  return {
    title: absoluteTitle ? { absolute: title } : title,
    description: desc,
    alternates: { canonical: absoluteUrl(path) },
    openGraph: {
      title, description: desc, url: absoluteUrl(path), siteName, locale: "en_IN", type: "website",
      ...(images?.length ? { images } : {}),
    },
    twitter: {
      card: images?.length ? "summary_large_image" : "summary",
      title, description: desc,
      ...(images?.length ? { images: images.map((i) => i.url) } : {}),
    },
    ...(noindex ? { robots: { index: false, follow: true } } : {}),
  };
}

/** Serialise JSON-LD for a <script> tag; "<" is escaped so content can't close the tag. */
export function jsonLd(data: unknown) {
  return JSON.stringify(data).replace(/</g, "\\u003c");
}

export function breadcrumbLd(items: { name: string; path: string }[]) {
  return {
    "@context": "https://schema.org",
    "@type": "BreadcrumbList",
    itemListElement: items.map((it, i) => ({ "@type": "ListItem", position: i + 1, name: it.name, item: absoluteUrl(it.path) })),
  };
}
