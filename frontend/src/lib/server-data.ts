import { connection } from "next/server";
import { cache } from "react";

import { api, qs } from "./api";
import type { HomepagePublic, MaterialDetail, Occasion, SitemapData } from "./cms";
import type { Category, Facets, Material, Page, ProductCard, ProductDetail, SiteInfo } from "./types";

/** Server-only fetch: always rendered per request so catalogue edits show immediately. */
async function get<T>(path: string): Promise<T> {
  await connection();
  return api<T>(path);
}

export const getCategories = () => get<Category[]>("/categories");
export const getCategory = (slug: string) => get<Category>(`/categories/${encodeURIComponent(slug)}`);
export const getMaterials = () => get<Material[]>("/materials");
// Memoised per request: layouts, metadata and pages share one fetch.
export const getSite = cache(() => get<SiteInfo>("/site"));
export const getFacets = () => get<Facets>("/products/facets");
export const getProduct = cache((slug: string) => get<ProductDetail>(`/products/${encodeURIComponent(slug)}`));
export const getRelated = (slug: string) => get<ProductCard[]>(`/products/${encodeURIComponent(slug)}/related?limit=4`);
export const getProducts = (params: Record<string, string | number | boolean | undefined>) =>
  get<Page<ProductCard>>(`/products${qs(params)}`);

export const getHomepage = () => get<HomepagePublic>("/homepage");
export const getOccasions = () => get<Occasion[]>("/occasions");
export const getOccasion = cache((slug: string) => get<Occasion>(`/occasions/${encodeURIComponent(slug)}`));
export const getMaterial = cache((slug: string) => get<MaterialDetail>(`/materials/${encodeURIComponent(slug)}`));
export const getSitemapData = () => get<SitemapData>("/sitemap");

export async function safe<T>(p: Promise<T>, fallback: T): Promise<T> {
  try {
    return await p;
  } catch {
    return fallback;
  }
}
