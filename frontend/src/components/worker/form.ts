import type { Availability, Category, Color, ImageStaff, Material, ProductStaff, ProductStaffListItem, VariantStaff } from "@/lib/types";

// ---------- API shapes used only by the worker portal ----------
export type Issue = { field: string; message: string };
export type WorkerImage = ImageStaff & { upload_key?: string | null };
export type WorkerProduct = Omit<ProductStaff, "images"> & { images: WorkerImage[]; completeness?: Issue[] };
export type Recent = {
  category_ids: number[]; material_ids: number[]; color_ids: number[];
  weave_types: string[]; border_types: string[]; occasions: string[];
};
export type WorkerOptions = { categories: Category[]; materials: Material[]; colors: Color[]; recent?: Recent };
export type LastSaree = {
  source: { id: number; name: string; sku: string; category: string | null };
  fields: Record<string, string | number | boolean | null>;
};
export type WorkerItem = ProductStaffListItem & {
  last_activity_at: string; feedback: string | null; feedback_action: string | null;
  feedback_at: string | null; feedback_by: string | null; missing: string[];
};

// ---------- form ----------
export type WorkerForm = {
  name: string; short_description: string; description: string;
  price: string; compare_at_price: string; availability: Availability; stock_quantity: string;
  category_id: string; material_id: string; primary_color_id: string; secondary_color_ids: number[];
  tags: string; pattern: string; occasion: string; region: string; search_keywords: string;
  weave_type: string; border_type: string; pallu_details: string; zari_details: string;
  length_m: string; width_m: string; has_blouse_piece: boolean; blouse_description: string; care_instructions: string;
  // Not edited here but sent back unchanged so nothing is lost (variants, admin-only fields).
  sku: string; slug: string; is_featured: boolean; handloom_verified: boolean; artisan_info: string; variants: VariantStaff[];
};

export const EMPTY: WorkerForm = {
  name: "", short_description: "", description: "", price: "", compare_at_price: "", availability: "in_stock",
  stock_quantity: "", category_id: "", material_id: "", primary_color_id: "", secondary_color_ids: [], tags: "",
  pattern: "", occasion: "", region: "", search_keywords: "", weave_type: "", border_type: "", pallu_details: "",
  zari_details: "", length_m: "6.3", width_m: "1.18", has_blouse_piece: true, blouse_description: "",
  care_instructions: "", sku: "", slug: "", is_featured: false, handloom_verified: false, artisan_info: "", variants: [],
};

const s = (v: unknown) => (v === null || v === undefined ? "" : String(v));

export function toForm(p: WorkerProduct): WorkerForm {
  return {
    name: p.name, short_description: s(p.short_description), description: s(p.description),
    price: s(p.price), compare_at_price: s(p.compare_at_price), availability: p.availability,
    stock_quantity: s(p.stock_quantity), category_id: s(p.category_id), material_id: s(p.material_id),
    primary_color_id: s(p.primary_color_id), secondary_color_ids: p.secondary_color_ids, tags: p.tags.join(", "),
    pattern: s(p.pattern), occasion: s(p.occasion), region: s(p.region), search_keywords: s(p.search_keywords),
    weave_type: s(p.weave_type), border_type: s(p.border_type), pallu_details: s(p.pallu_details),
    zari_details: s(p.zari_details), length_m: s(p.length_m), width_m: s(p.width_m),
    has_blouse_piece: p.has_blouse_piece, blouse_description: s(p.blouse_description),
    care_instructions: s(p.care_instructions), sku: p.sku, slug: p.slug, is_featured: p.is_featured,
    handloom_verified: p.handloom_verified, artisan_info: s(p.artisan_info), variants: p.variants,
  };
}

/** Indian-style "24,500" or "₹ 24500" become "24500". */
export const cleanMoney = (v: string) => v.replace(/[₹,\s]/g, "");

export function toPayload(f: WorkerForm) {
  const n = (v: string) => (v.trim() === "" ? null : v.trim());
  const id = (v: string) => (v ? Number(v) : null);
  return {
    name: f.name.trim(), sku: n(f.sku), slug: n(f.slug), short_description: n(f.short_description),
    description: n(f.description), price: n(cleanMoney(f.price)) ?? "0", compare_at_price: n(cleanMoney(f.compare_at_price)),
    currency: "INR", availability: f.availability, stock_quantity: f.stock_quantity.trim() ? Number(f.stock_quantity) : null,
    is_featured: f.is_featured, category_id: id(f.category_id), material_id: id(f.material_id),
    primary_color_id: id(f.primary_color_id), secondary_color_ids: f.secondary_color_ids,
    tags: f.tags.split(",").map((t) => t.trim()).filter(Boolean), pattern: n(f.pattern), occasion: n(f.occasion),
    region: n(f.region), search_keywords: n(f.search_keywords), weave_type: n(f.weave_type),
    border_type: n(f.border_type), pallu_details: n(f.pallu_details), zari_details: n(f.zari_details),
    length_m: n(f.length_m), width_m: n(f.width_m), has_blouse_piece: f.has_blouse_piece,
    blouse_description: f.has_blouse_piece ? n(f.blouse_description) : null, care_instructions: n(f.care_instructions),
    handloom_verified: f.handloom_verified, artisan_info: f.handloom_verified ? n(f.artisan_info) : null,
    variants: f.variants.map((v) => ({
      id: v.id, name: v.name, sku: v.sku || null, color_id: v.color_id, availability: v.availability, image_id: v.image_id,
      price_override: v.price_override === null ? null : String(v.price_override),
    })),
  };
}

/**
 * A stable fingerprint of what a save would store, ignoring formatting the server
 * normalises (number formats, tag case/order, colour order). Used to tell "nothing
 * changed" from real edits, and a lost-but-applied save from a real conflict.
 */
export function fingerprint(f: WorkerForm): string {
  const p = toPayload(f);
  const num = (v: string | null) => (v === null || !Number.isFinite(Number(v)) ? v : Number(v).toFixed(2));
  const tags = [...new Set(p.tags.map((t) => t.toLowerCase()))].sort();
  return JSON.stringify({
    ...p, price: num(p.price), compare_at_price: num(p.compare_at_price), length_m: num(p.length_m), width_m: num(p.width_m),
    secondary_color_ids: [...p.secondary_color_ids].sort((a, b) => a - b), tags,
    variants: p.variants.map((v) => ({ ...v, id: undefined, price_override: num(v.price_override) })),
  });
}

/** Fields "Start from my last saree" may fill (the server decides which it sends). */
export function applyTemplate(f: WorkerForm, fields: LastSaree["fields"]): WorkerForm {
  const next = { ...f };
  for (const [k, v] of Object.entries(fields)) {
    if (!(k in next) || ["name", "sku", "slug", "variants", "primary_color_id"].includes(k)) continue;
    (next as Record<string, unknown>)[k] = typeof v === "boolean" ? v : v === null ? "" : String(v);
  }
  return next;
}
