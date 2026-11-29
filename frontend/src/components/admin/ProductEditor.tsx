"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";

import { ApiError, qs } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { AssistResult, Availability, Category, Color, Material, ProductStaff, VariantStaff } from "@/lib/types";

import { AiPanel } from "./AiPanel";
import { AssistPanel } from "./AssistPanel";
import { endpoints, type Mode } from "./endpoints";
import { useAction } from "./hooks";
import { ImageManager } from "./ImageManager";
import { Button, Card, ErrorNote, Field, Spinner, StatusBadge } from "./ui";
import { WorkflowPanel } from "./WorkflowPanel";

type Options = { categories: Category[]; materials: Material[]; colors: Color[] };

type Form = {
  name: string; sku: string; slug: string; short_description: string; description: string;
  price: string; compare_at_price: string; availability: Availability; stock_quantity: string; is_featured: boolean;
  category_id: string; material_id: string; primary_color_id: string; secondary_color_ids: number[]; tags: string;
  pattern: string; occasion: string; region: string; search_keywords: string;
  weave_type: string; border_type: string; pallu_details: string; zari_details: string;
  length_m: string; width_m: string; has_blouse_piece: boolean; blouse_description: string; care_instructions: string;
  handloom_verified: boolean; artisan_info: string; variants: VariantStaff[];
};

const EMPTY: Form = {
  name: "", sku: "", slug: "", short_description: "", description: "", price: "", compare_at_price: "",
  availability: "in_stock", stock_quantity: "", is_featured: false, category_id: "", material_id: "",
  primary_color_id: "", secondary_color_ids: [], tags: "", pattern: "", occasion: "", region: "", search_keywords: "",
  weave_type: "", border_type: "", pallu_details: "", zari_details: "", length_m: "6.3", width_m: "1.18",
  has_blouse_piece: true, blouse_description: "", care_instructions: "", handloom_verified: false, artisan_info: "", variants: [],
};

const OCCASIONS = ["Wedding", "Festive", "Pooja", "Office & day events", "Daily wear", "Evening", "Party"];

function toForm(p: ProductStaff): Form {
  const s = (v: unknown) => (v === null || v === undefined ? "" : String(v));
  return {
    name: p.name, sku: p.sku, slug: p.slug, short_description: s(p.short_description), description: s(p.description),
    price: s(p.price), compare_at_price: s(p.compare_at_price), availability: p.availability, stock_quantity: s(p.stock_quantity),
    is_featured: p.is_featured, category_id: s(p.category_id), material_id: s(p.material_id), primary_color_id: s(p.primary_color_id),
    secondary_color_ids: p.secondary_color_ids, tags: p.tags.join(", "), pattern: s(p.pattern), occasion: s(p.occasion),
    region: s(p.region), search_keywords: s(p.search_keywords), weave_type: s(p.weave_type), border_type: s(p.border_type),
    pallu_details: s(p.pallu_details), zari_details: s(p.zari_details), length_m: s(p.length_m), width_m: s(p.width_m),
    has_blouse_piece: p.has_blouse_piece, blouse_description: s(p.blouse_description), care_instructions: s(p.care_instructions),
    handloom_verified: p.handloom_verified, artisan_info: s(p.artisan_info), variants: p.variants,
  };
}

function toPayload(f: Form) {
  const n = (v: string) => (v.trim() === "" ? null : v.trim());
  const id = (v: string) => (v ? Number(v) : null);
  return {
    name: f.name.trim(), sku: n(f.sku), slug: n(f.slug), short_description: n(f.short_description), description: n(f.description),
    price: f.price.trim() || "0", compare_at_price: n(f.compare_at_price), availability: f.availability,
    stock_quantity: f.stock_quantity ? Number(f.stock_quantity) : null, is_featured: f.is_featured,
    category_id: id(f.category_id), material_id: id(f.material_id), primary_color_id: id(f.primary_color_id),
    secondary_color_ids: f.secondary_color_ids, tags: f.tags.split(",").map((t) => t.trim()).filter(Boolean),
    pattern: n(f.pattern), occasion: n(f.occasion), region: n(f.region), search_keywords: n(f.search_keywords),
    weave_type: n(f.weave_type), border_type: n(f.border_type), pallu_details: n(f.pallu_details), zari_details: n(f.zari_details),
    length_m: n(f.length_m), width_m: n(f.width_m), has_blouse_piece: f.has_blouse_piece,
    blouse_description: f.has_blouse_piece ? n(f.blouse_description) : null, care_instructions: n(f.care_instructions),
    handloom_verified: f.handloom_verified, artisan_info: f.handloom_verified ? n(f.artisan_info) : null,
    variants: f.variants.map((v) => ({
      id: v.id, name: v.name, sku: v.sku || null, color_id: v.color_id, availability: v.availability, image_id: v.image_id,
      price_override: v.price_override === null || (v.price_override as unknown) === "" ? null : String(v.price_override),
    })),
  };
}

export function ProductEditor({ mode, productId }: { mode: Mode; productId?: number }) {
  const ep = endpoints(mode);
  const router = useRouter();
  const { call } = useAuth();
  const [options, setOptions] = useState<Options | null>(null);
  const [product, setProduct] = useState<ProductStaff | null>(null);
  const [form, setForm] = useState<Form>(EMPTY);
  const [loadError, setLoadError] = useState<unknown>(null);
  const [dirty, setDirty] = useState(false);
  const [saved, setSaved] = useState(false);
  const [duplicate, setDuplicate] = useState(false);
  const [assist, setAssist] = useState<AssistResult | null>(null);
  const save = useAction();

  useEffect(() => {
    const loadOptions = mode === "admin"
      ? Promise.all([call<Category[]>("/admin/categories"), call<Material[]>("/admin/materials"), call<Color[]>("/admin/colors")])
          .then(([categories, materials, colors]) => ({ categories, materials, colors }))
      : call<Options>("/worker/options");
    Promise.all([loadOptions, productId ? call<ProductStaff>(ep.one(productId)) : Promise.resolve(null)])
      .then(([o, p]) => {
        setOptions(o);
        if (p) {
          setProduct(p);
          setForm(toForm(p));
        }
      })
      .catch(setLoadError);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [productId, mode]);

  useEffect(() => {
    if (!dirty) return;
    const warn = (e: BeforeUnloadEvent) => e.preventDefault();
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [dirty]);

  const refreshProduct = useCallback(async () => {
    if (!productId) return;
    const p = await call<ProductStaff>(ep.one(productId));
    setProduct(p);
  }, [productId, call, ep]);

  const set = <K extends keyof Form>(k: K, v: Form[K]) => {
    setForm((f) => ({ ...f, [k]: v }));
    setDirty(true);
    setSaved(false);
  };

  const fieldError = (name: string) => {
    const e = save.error;
    if (!(e instanceof ApiError)) return undefined;
    return e.fieldErrors.find((d) => d.field === name || d.field.startsWith(`${name}.`))?.message.replace(/^Value error, /, "");
  };

  async function submit(allowDuplicate = false) {
    const result = await save.run(async () => {
      try {
        const body = toPayload(form);
        if (product) return await call<ProductStaff>(ep.one(product.id), { method: "PUT", body });
        return await call<ProductStaff>(`${ep.create}${qs({ allow_duplicate: allowDuplicate || undefined })}`, { method: "POST", body });
      } catch (err) {
        setDuplicate(err instanceof ApiError && err.code === "possible_duplicate");
        throw err;
      }
    });
    if (!result) return;
    setDirty(false);
    setDuplicate(false);
    if (!product) {
      router.replace(ep.editPage(result.id));
      return;
    }
    setProduct(result);
    setForm(toForm(result));
    setSaved(true);
  }

  if (loadError) return <ErrorNote error={loadError} />;
  if (!options || (productId && !product)) return <Spinner />;

  const editable = product ? product.can_edit : true;
  const admin = mode === "admin";
  const input = (k: keyof Form, props: React.InputHTMLAttributes<HTMLInputElement> = {}) => (
    <input className="field-input" value={form[k] as string} onChange={(e) => set(k, e.target.value as never)}
      aria-invalid={!!fieldError(k)} disabled={!editable} {...props} />
  );
  const select = (k: keyof Form, items: { id: number; name: string; is_active?: boolean }[], placeholder: string) => (
    <select className="field-input" value={form[k] as string} onChange={(e) => set(k, e.target.value as never)} disabled={!editable} aria-invalid={!!fieldError(k)}>
      <option value="">{placeholder}</option>
      {items.filter((i) => i.is_active !== false || String(i.id) === form[k]).map((i) => <option key={i.id} value={i.id}>{i.name}</option>)}
    </select>
  );

  const backHref = admin ? "/admin/products" : "/admin/submissions";

  return (
    <div>
      <div className="mb-6 flex flex-wrap items-center justify-between gap-3">
        <div>
          <Link href={backHref} className="text-sm text-muted hover:text-ink">← Back</Link>
          <h1 className="mt-1 text-4xl">{product ? product.name : admin ? "New product" : "New submission"}</h1>
          {product && (
            <p className="mt-1 flex flex-wrap items-center gap-2 text-sm text-muted">
              <StatusBadge status={product.status} /> {product.sku}
              {product.status === "published" && <Link href={`/sarees/${product.slug}`} target="_blank" className="text-neel underline">View on store</Link>}
            </p>
          )}
        </div>
        {editable && (
          <div className="flex items-center gap-3">
            {saved && <span role="status" className="text-sm font-medium text-parrot">Saved</span>}
            {dirty && <span className="text-sm text-muted">Unsaved changes</span>}
            <Button onClick={() => submit()} disabled={save.busy} className="px-6 py-2.5">
              {save.busy ? "Saving…" : product ? "Save changes" : "Create draft"}
            </Button>
          </div>
        )}
      </div>

      {!editable && product && (
        <p className="mb-4 rounded-md bg-neel-soft px-4 py-3 text-sm text-neel">
          This listing is read-only in its current status{product.status === "archived" ? ". Restore it to edit." : "."}
        </p>
      )}
      {save.error ? (
        <div className="mb-4 space-y-2">
          <ErrorNote error={save.error} />
          {duplicate && <Button variant="secondary" onClick={() => submit(true)}>It&rsquo;s a different saree, save anyway</Button>}
        </div>
      ) : null}

      <div className="grid gap-6 xl:grid-cols-[1fr_380px]">
        <div className="space-y-6">
          <Card title="Basics">
            <div className="grid gap-4 sm:grid-cols-2">
              <Field label="Name" error={fieldError("name")} className="sm:col-span-2">{input("name", { required: true, maxLength: 200 })}</Field>
              <Field label="SKU" hint={product ? undefined : "Leave blank to generate one"} error={fieldError("sku")}>{input("sku", { maxLength: 64 })}</Field>
              {admin && <Field label="URL slug" hint="Lowercase words joined by hyphens" error={fieldError("slug")}>{input("slug", { maxLength: 220 })}</Field>}
              <Field label="Short description" hint="One line shown under the name" error={fieldError("short_description")} className="sm:col-span-2">{input("short_description", { maxLength: 300 })}</Field>
              <Field label="Description" hint="At least 40 characters. Only describe what you can see or have confirmed." error={fieldError("description")} className="sm:col-span-2">
                <textarea className="field-input" rows={6} value={form.description} onChange={(e) => set("description", e.target.value)} disabled={!editable} maxLength={10000} />
              </Field>
            </div>
          </Card>

          <Card title="Price and stock">
            <div className="grid gap-4 sm:grid-cols-3">
              <Field label="Price (₹)" error={fieldError("price")}>{input("price", { inputMode: "decimal", required: true })}</Field>
              <Field label="Compare-at price (₹)" hint="Optional original price" error={fieldError("compare_at_price")}>{input("compare_at_price", { inputMode: "decimal" })}</Field>
              <Field label="Stock" hint="Blank if woven to order" error={fieldError("stock_quantity")}>{input("stock_quantity", { inputMode: "numeric" })}</Field>
              <Field label="Availability">
                <select className="field-input" value={form.availability} onChange={(e) => set("availability", e.target.value as Availability)} disabled={!editable}>
                  <option value="in_stock">Ready to ship</option>
                  <option value="made_to_order">Woven to order</option>
                  <option value="out_of_stock">Sold out</option>
                </select>
              </Field>
              {admin && (
                <label className="flex items-center gap-2 self-end pb-2 text-sm font-medium">
                  <input type="checkbox" className="h-4 w-4 accent-rani" checked={form.is_featured} onChange={(e) => set("is_featured", e.target.checked)} disabled={!editable} />
                  Feature on the home page
                </label>
              )}
            </div>
          </Card>

          <Card title="Classification">
            <div className="grid gap-4 sm:grid-cols-3">
              <Field label="Weave / category" error={fieldError("category_id")}>{select("category_id", options.categories, "Choose…")}</Field>
              <Field label="Fabric" error={fieldError("material_id")}>{select("material_id", options.materials, "Choose…")}</Field>
              <Field label="Main colour" error={fieldError("primary_color_id")}>{select("primary_color_id", options.colors, "Choose…")}</Field>
              <Field label="Other colours" className="sm:col-span-3">
                <div className="flex flex-wrap gap-1.5">
                  {options.colors.filter((c) => c.is_active).map((c) => {
                    const on = form.secondary_color_ids.includes(c.id);
                    return (
                      <button key={c.id} type="button" disabled={!editable} aria-pressed={on}
                        onClick={() => set("secondary_color_ids", on ? form.secondary_color_ids.filter((x) => x !== c.id) : [...form.secondary_color_ids, c.id])}
                        className={`flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs ${on ? "border-ink bg-mist font-semibold" : "border-line"}`}>
                        <span className="h-3 w-3 rounded-full border border-black/10" style={{ background: c.hex }} />{c.name}
                      </button>
                    );
                  })}
                </div>
              </Field>
              <Field label="Occasion">
                <input className="field-input" list="occasions" value={form.occasion} onChange={(e) => set("occasion", e.target.value)} disabled={!editable} />
                <datalist id="occasions">{OCCASIONS.map((o) => <option key={o} value={o} />)}</datalist>
              </Field>
              <Field label="Pattern">{input("pattern", { placeholder: "e.g. temple buttas" })}</Field>
              <Field label="Tags" hint="Comma separated">{input("tags")}</Field>
              <Field label="Search keywords" hint="Extra words shoppers might type" className="sm:col-span-3">{input("search_keywords", { maxLength: 500 })}</Field>
            </div>
          </Card>

          <Card title="Saree details">
            <div className="grid gap-4 sm:grid-cols-2">
              <Field label="Weave type">{input("weave_type", { placeholder: "e.g. Korvai, double ikat" })}</Field>
              <Field label="Border">{input("border_type", { placeholder: "e.g. emerald temple border" })}</Field>
              <Field label="Pallu">{input("pallu_details")}</Field>
              <Field label="Zari">{input("zari_details", { placeholder: "e.g. gold-tested zari" })}</Field>
              <Field label="Length (m)" error={fieldError("length_m")}>{input("length_m", { inputMode: "decimal" })}</Field>
              <Field label="Width (m)" error={fieldError("width_m")}>{input("width_m", { inputMode: "decimal" })}</Field>
              <label className="flex items-center gap-2 text-sm font-medium">
                <input type="checkbox" className="h-4 w-4 accent-rani" checked={form.has_blouse_piece} onChange={(e) => set("has_blouse_piece", e.target.checked)} disabled={!editable} />
                Includes blouse piece
              </label>
              {form.has_blouse_piece && <Field label="Blouse piece">{input("blouse_description", { placeholder: "e.g. 0.8 m running blouse" })}</Field>}
              <Field label="Care instructions" className="sm:col-span-2">
                <textarea className="field-input" rows={2} value={form.care_instructions} onChange={(e) => set("care_instructions", e.target.value)} disabled={!editable} />
              </Field>
            </div>
          </Card>

          <Card title="Origin">
            <div className="grid gap-4 sm:grid-cols-2">
              <Field label="Weaving region" hint={form.handloom_verified ? "Shown on the store" : "Hidden on the store until origin is verified"}>{input("region")}</Field>
              {admin ? (
                <label className="flex items-center gap-2 self-center text-sm font-medium">
                  <input type="checkbox" className="h-4 w-4 accent-rani" checked={form.handloom_verified} onChange={(e) => set("handloom_verified", e.target.checked)} disabled={!editable} />
                  Handloom origin verified
                </label>
              ) : (
                <p className="self-center text-sm text-muted">An admin verifies handloom origin during review.</p>
              )}
              {admin && form.handloom_verified && (
                <Field label="About the weaver" error={fieldError("artisan_info")} className="sm:col-span-2">
                  <textarea className="field-input" rows={2} value={form.artisan_info} onChange={(e) => set("artisan_info", e.target.value)} disabled={!editable} />
                </Field>
              )}
            </div>
          </Card>

          <Card title="Options" actions={editable && (
            <Button variant="ghost" onClick={() => set("variants", [...form.variants, { id: null, name: "", sku: "", color_id: null, price_override: null, availability: "in_stock", image_id: null }])}>
              + Add option
            </Button>
          )}>
            {form.variants.length === 0 ? (
              <p className="text-sm text-muted">No options. Add one for blouse stitching or colour variations.</p>
            ) : (
              <div className="space-y-3">
                {form.variants.map((v, i) => {
                  const upd = (patch: Partial<VariantStaff>) => set("variants", form.variants.map((x, j) => (j === i ? { ...x, ...patch } : x)));
                  return (
                    <div key={v.id ?? `new-${i}`} className="grid items-end gap-2 rounded-md bg-mist p-3 sm:grid-cols-[2fr_1fr_1fr_1fr_auto]">
                      <Field label="Option name" error={fieldError(`variants.${i}`)}>
                        <input className="field-input" value={v.name} onChange={(e) => upd({ name: e.target.value })} disabled={!editable} />
                      </Field>
                      <Field label="SKU"><input className="field-input" value={v.sku} placeholder="auto" onChange={(e) => upd({ sku: e.target.value })} disabled={!editable} /></Field>
                      <Field label="Price (₹)"><input className="field-input" value={v.price_override ?? ""} placeholder="same" onChange={(e) => upd({ price_override: (e.target.value || null) as unknown as number })} disabled={!editable} /></Field>
                      <Field label="Availability">
                        <select className="field-input" value={v.availability} onChange={(e) => upd({ availability: e.target.value as Availability })} disabled={!editable}>
                          <option value="in_stock">Ready</option><option value="made_to_order">To order</option><option value="out_of_stock">Sold out</option>
                        </select>
                      </Field>
                      {editable && <Button variant="ghost" className="!text-rani" onClick={() => set("variants", form.variants.filter((_, j) => j !== i))}>Remove</Button>}
                    </div>
                  );
                })}
              </div>
            )}
          </Card>

          {product ? (
            <ImageManager mode={mode} product={product} onChange={setProduct} suggestedAlt={assist?.suggestions.alt_texts} />
          ) : (
            <Card title="Photos"><p className="text-sm text-muted">Create the draft first, then add photos.</p></Card>
          )}
          {product && admin && <AiPanel product={product} onImagesChanged={refreshProduct} />}
        </div>

        {product && (
          <div className="space-y-6">
            <WorkflowPanel mode={mode} product={product} onChange={(p) => { setProduct(p); if (!dirty) setForm(toForm(p)); }} />
            <AssistPanel
              mode={mode}
              productId={product.id}
              result={assist}
              setResult={setAssist}
              editable={editable}
              onApply={(field, value) => set(field, (Array.isArray(value) ? value.join(", ") : value) as never)}
            />
          </div>
        )}
      </div>
    </div>
  );
}
