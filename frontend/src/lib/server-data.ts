import { connection } from "next/server";

import { api, qs } from "./api";
import type { Category, Facets, Material, Page, ProductCard, ProductDetail, SiteInfo } from "./types";

/** Server-only fetch: always rendered per request so catalogue edits show immediately. */
async function get<T>(path: string): Promise<T> {
  await connection();
  return api<T>(path);
}

export const getCategories = () => get<Category[]>("/categories");
export const getCategory = (slug: string) => get<Category>(`/categories/${encodeURIComponent(slug)}`);
export const getMaterials = () => get<Material[]>("/materials");
export const getSite = () => get<SiteInfo>("/site");
export const getFacets = () => get<Facets>("/products/facets");
export const getProduct = (slug: string) => get<ProductDetail>(`/products/${encodeURIComponent(slug)}`);
export const getRelated = (slug: string) => get<ProductCard[]>(`/products/${encodeURIComponent(slug)}/related?limit=4`);
export const getProducts = (params: Record<string, string | number | boolean | undefined>) =>
  get<Page<ProductCard>>(`/products${qs(params)}`);

export async function safe<T>(p: Promise<T>, fallback: T): Promise<T> {
  try {
    return await p;
  } catch {
    return fallback;
  }
}
