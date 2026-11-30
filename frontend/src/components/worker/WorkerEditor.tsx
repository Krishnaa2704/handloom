"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

import { ApiError, qs } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { dateTime } from "@/lib/format";
import type { Availability } from "@/lib/types";

import { ErrorNote, Spinner, StatusBadge } from "../admin/ui";
import { applyTemplate, cleanMoney, type LastSaree, type WorkerForm, type WorkerOptions, type WorkerProduct } from "./form";
import { PhotoUploader } from "./PhotoUploader";
import { useDraft, type SaveState } from "./useDraft";

const OCCASIONS = ["Wedding", "Festive", "Pooja", "Office & day events", "Daily wear", "Evening", "Party"];
const time = (d: Date) => d.toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit" });

function statusText(state: SaveState, savedAt: Date | null, isNew: boolean): { text: string; tone: string } {
  switch (state) {
    case "saving": return { text: "Saving…", tone: "text-muted" };
    case "saved": return { text: savedAt ? `Saved at ${time(savedAt)}` : "All changes saved", tone: "text-parrot" };
    case "dirty": return { text: "Unsaved changes…", tone: "text-muted" };
    case "needs_name": return { text: "Add a name (3+ letters) to save this draft", tone: "text-rani-dark" };
    case "error": return { text: "Not saved – retry", tone: "text-rani-dark" };
    case "offline": return { text: "Offline – kept on this phone, not yet saved to the server", tone: "text-rani-dark" };
    case "invalid": return { text: "Not saved – fix the highlighted fields", tone: "text-rani-dark" };
    case "conflict": return { text: "Not saved – changed somewhere else", tone: "text-rani-dark" };
    case "duplicate": return { text: "Not saved – possible duplicate", tone: "text-rani-dark" };
    case "locked": return { text: "Read-only in this status", tone: "text-muted" };
    default: return { text: isNew ? "Not saved yet" : "", tone: "text-muted" };
  }
}

/** Mobile-first saree form for workers: autosave, local recovery copy, photo uploads, submit. */
export function WorkerEditor({ productId }: { productId?: number }) {
  const { call, me } = useAuth();
  const [options, setOptions] = useState<WorkerOptions | null>(null);
  const [optionsError, setOptionsError] = useState<unknown>(null);
  const [last, setLast] = useState<LastSaree | null>(null);
  const [undo, setUndo] = useState<WorkerForm | null>(null);
  const [photosPending, setPhotosPending] = useState(0);
  const [actionError, setActionError] = useState<unknown>(null);
  const [acting, setActing] = useState(false);
  const [comment, setComment] = useState("");
  const [allColours, setAllColours] = useState(false);

  const onCreated = useCallback((p: WorkerProduct) => {
    // Keep this page (and any photos waiting to upload) mounted; just fix the address.
    window.history.replaceState(null, "", `/admin/submissions/${p.id}`);
  }, []);
  const d = useDraft(productId ?? null, me?.id ?? null, onCreated);
  const { product, form, setField } = d;

  useEffect(() => {
    call<WorkerOptions>("/worker/options").then(setOptions).catch(setOptionsError);
  }, [call]);

  const isDraftStart = !product || (product.status === "draft" && !product.category_id);
  useEffect(() => {
    if (!isDraftStart) return;
    call<LastSaree | null>(`/worker/last-saree${qs({ exclude_id: product?.id })}`).then(setLast).catch(() => setLast(null));
  }, [call, isDraftStart, product?.id]);

  if (d.loadError || optionsError) return <ErrorNote error={d.loadError ?? optionsError} />;
  if (!d.loaded || !options) return <Spinner />;

  const editable = product ? product.can_edit : true;
  const status = statusText(d.state, d.savedAt, !product);
  const fieldError = (name: string) => {
    const e = d.state === "invalid" ? d.error : actionError;
    if (!(e instanceof ApiError)) return undefined;
    return e.fieldErrors.find((x) => x.field === name || x.field.startsWith(`${name}.`))?.message.replace(/^Value error, /, "");
  };
  const recent = options.recent;
  const ordered = <T extends { id: number; is_active?: boolean }>(items: T[], recentIds: number[] = [], current = "") => {
    const usable = items.filter((i) => i.is_active !== false || String(i.id) === current);
    const top = recentIds.map((id) => usable.find((i) => i.id === id)).filter((i): i is T => !!i);
    return { top, rest: usable.filter((i) => !recentIds.includes(i.id)) };
  };
  const selectFor = (k: "category_id" | "material_id", items: { id: number; name: string; is_active?: boolean }[], recentIds?: number[]) => {
    const { top, rest } = ordered(items, recentIds, form[k]);
    return (
      <select id={k} className="field-input min-h-11" value={form[k]} disabled={!editable} aria-invalid={!!fieldError(k)}
        onChange={(e) => setField(k, e.target.value)}>
        <option value="">Choose…</option>
        {top.length > 0 && <optgroup label="Recently used">{top.map((i) => <option key={`r${i.id}`} value={i.id}>{i.name}</option>)}</optgroup>}
        <optgroup label={top.length ? "All" : "Options"}>{rest.map((i) => <option key={i.id} value={i.id}>{i.name}</option>)}</optgroup>
      </select>
    );
  };
  const text = (k: keyof WorkerForm, label: string, props: React.InputHTMLAttributes<HTMLInputElement> = {}, hint?: string) => (
    <div>
      <label htmlFor={k} className="text-sm font-medium">{label}</label>
      <input id={k} className="field-input mt-1 min-h-11" value={form[k] as string} disabled={!editable}
        aria-invalid={!!fieldError(k)} aria-describedby={fieldError(k) || hint ? `${k}-note` : undefined}
        onChange={(e) => setField(k, e.target.value as never)} {...props} />
      {(fieldError(k) || hint) && <p id={`${k}-note`} className={`mt-0.5 text-xs ${fieldError(k) ? "font-medium text-rani" : "text-muted"}`}>{fieldError(k) ?? hint}</p>}
    </div>
  );

  const lastDecision = product?.reviews.find((r) => ["changes_requested", "rejected"].includes(r.action) && r.comment);
  const missing = product?.completeness ?? [];

  async function act(action: "submit" | "reopen" | "comment") {
    setActionError(null);
    if (action === "submit") {
      if (photosPending > 0) {
        setActionError(new Error(`${photosPending} photo${photosPending > 1 ? "s are" : " is"} not uploaded yet. Wait for them, retry them or drop them first.`));
        return;
      }
      const ok = await d.flush();
      if (!ok || d.hasUnsaved()) {
        setActionError(new Error("Your latest changes aren't saved to the server yet, so the saree wasn't submitted. Check the message above and try again."));
        return;
      }
    }
    if (!product) return;
    setActing(true);
    try {
      const res = await call<WorkerProduct>(`/worker/submissions/${product.id}/${action}`, {
        method: "POST", body: action === "comment" ? { comment: comment.trim() } : undefined,
      });
      d.replaceProduct(res);
      if (action === "comment") setComment("");
    } catch (e) {
      setActionError(e);
    } finally {
      setActing(false);
    }
  }

  const colourList = ordered(options.colors, recent?.color_ids, form.primary_color_id);
  const colours = allColours || colourList.top.length === 0 ? [...colourList.top, ...colourList.rest] : colourList.top;

  return (
    <div className="mx-auto max-w-3xl pb-4">
      <Link href="/admin/submissions" className="inline-flex min-h-11 items-center text-sm text-muted hover:text-ink">← My submissions</Link>
      <h1 className="break-words text-3xl sm:text-4xl">{product ? product.name : "New saree"}</h1>
      {product && (
        <p className="mt-1 flex flex-wrap items-center gap-2 text-sm text-muted">
          <StatusBadge status={product.status} /> <span className="break-all">{product.sku}</span>
        </p>
      )}

      <div className="mt-4 space-y-3">
        {product?.status === "changes_requested" && (
          <div role="note" className="rounded-md border-l-4 border-zari bg-zari-light/50 p-3 text-sm">
            <p className="font-semibold">Changes requested{lastDecision?.author ? ` by ${lastDecision.author.full_name}` : ""}</p>
            {lastDecision?.comment && <p className="mt-1 whitespace-pre-line text-base">{lastDecision.comment}</p>}
            <p className="mt-1 text-muted">Fix it below (it saves as you go), then tap Resubmit.</p>
          </div>
        )}
        {product?.status === "rejected" && (
          <div role="note" className="rounded-md border-l-4 border-rani bg-[#fdf0f4] p-3 text-sm">
            <p className="font-semibold">Rejected</p>
            <p className="mt-1 whitespace-pre-line text-base">{product.rejection_reason ?? lastDecision?.comment}</p>
            <p className="mt-1 text-muted">Reopen it as a draft to correct it and submit again.</p>
          </div>
        )}
        {product && ["submitted", "under_review"].includes(product.status) && (
          <p className="rounded-md bg-neel-soft p-3 text-sm text-neel">Waiting for review. You can&rsquo;t edit while it&rsquo;s being reviewed.</p>
        )}

        {d.recovery && (
          <div role="alert" className="rounded-md border border-zari bg-zari-light/40 p-3 text-sm">
            <p className="font-semibold">Not yet saved to the server</p>
            <p>This phone kept changes from {dateTime(d.recovery.at)} that never reached the server{d.recovery.form.name ? ` (“${d.recovery.form.name}”)` : ""}.
              {product && d.recovery.base && d.recovery.base !== product.updated_at ? " The saree has changed since; restoring replaces those changes." : ""}</p>
            <div className="mt-2 flex flex-wrap gap-2">
              <button type="button" onClick={d.restoreRecovery} className="min-h-11 rounded-md bg-ink px-4 font-semibold text-white">Restore my changes</button>
              <button type="button" onClick={d.discardRecovery} className="min-h-11 rounded-md border border-line bg-white px-4">Discard them</button>
            </div>
          </div>
        )}

        {d.state === "conflict" && d.conflict && (
          <div role="alert" className="rounded-md border border-rani/40 bg-[#fdf0f4] p-3 text-sm">
            <p className="font-semibold">This saree was changed somewhere else</p>
            <p>Another tab, phone or a reviewer saved it at {dateTime(d.conflict.updated_at)}. Your changes are kept on this phone and are not saved yet.</p>
            <div className="mt-2 flex flex-wrap gap-2">
              <button type="button" onClick={() => d.resolveConflict("theirs")} className="min-h-11 rounded-md border border-line bg-white px-4">Load the other version</button>
              <button type="button" onClick={() => d.resolveConflict("mine")} className="min-h-11 rounded-md bg-ink px-4 font-semibold text-white">Keep mine and replace it</button>
            </div>
          </div>
        )}
        {d.state === "duplicate" && (
          <div role="alert" className="rounded-md border border-zari bg-zari-light/40 p-3 text-sm">
            <p className="font-semibold">A saree with the same name, category, colour and price already exists.</p>
            <div className="mt-2 flex flex-wrap gap-2">
              {d.error instanceof ApiError && (d.error.details as { product_id?: number } | null)?.product_id && (
                <Link href={`/admin/submissions/${(d.error.details as { product_id: number }).product_id}`} className="inline-flex min-h-11 items-center rounded-md border border-line bg-white px-4">Open it</Link>
              )}
              <button type="button" onClick={d.saveAsNew} className="min-h-11 rounded-md bg-ink px-4 font-semibold text-white">It&rsquo;s a different saree, save it</button>
            </div>
          </div>
        )}
        {["error", "offline", "locked"].includes(d.state) && <ErrorNote error={d.error} />}
        {d.state === "invalid" && <ErrorNote error={d.error} />}

        {editable && isDraftStart && last && (
          <div className="rounded-md border border-line bg-white p-3 text-sm">
            <p className="font-semibold">Start from my last saree</p>
            <p className="text-muted">{last.source.name}{last.source.category ? `, ${last.source.category}` : ""}. Copies weave, fabric, border, zari, care, prices, size, blouse piece and occasion. Not the name, colour, photos or SKU.</p>
            <button type="button" className="mt-2 min-h-11 rounded-md bg-ink px-4 font-semibold text-white"
              onClick={() => { setUndo(form); d.setForm((f) => applyTemplate(f, last.fields)); setLast(null); }}>
              Copy these details
            </button>
          </div>
        )}
        {undo && (
          <p role="status" className="flex flex-wrap items-center gap-2 rounded-md bg-neel-soft p-3 text-sm text-neel">
            Details copied. Check the price and details before submitting.
            <button type="button" className="min-h-11 px-2 font-semibold underline" onClick={() => { d.setForm(() => undo); setUndo(null); }}>Undo</button>
            <button type="button" className="min-h-11 px-2 underline" onClick={() => setUndo(null)}>OK</button>
          </p>
        )}
      </div>

      <div className="mt-4 space-y-4">
        <section className="rounded-lg border border-line bg-white p-4">
          {text("name", "Name", { required: true, maxLength: 200, autoComplete: "off", placeholder: "e.g. Rani pink Kanjivaram with temple border" },
            !product ? "Saving starts once the name has 3 letters." : undefined)}
        </section>

        <PhotoUploader product={product} editable={editable} onProductChange={d.replaceProduct} onBusyChange={setPhotosPending} />

        <section className="space-y-4 rounded-lg border border-line bg-white p-4">
          <h2 className="font-sans text-base font-semibold">Saree</h2>
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label htmlFor="category_id" className="text-sm font-medium">Weave / category</label>
              <div className="mt-1">{selectFor("category_id", options.categories, recent?.category_ids)}</div>
              {fieldError("category_id") && <p className="text-xs text-rani">{fieldError("category_id")}</p>}
            </div>
            <div>
              <label htmlFor="material_id" className="text-sm font-medium">Fabric</label>
              <div className="mt-1">{selectFor("material_id", options.materials, recent?.material_ids)}</div>
            </div>
          </div>
          <fieldset>
            <legend className="text-sm font-medium">Main colour</legend>
            <div className="mt-1 flex flex-wrap gap-2">
              {colours.map((c) => {
                const on = form.primary_color_id === String(c.id);
                return (
                  <button key={c.id} type="button" disabled={!editable} aria-pressed={on} onClick={() => setField("primary_color_id", on ? "" : String(c.id))}
                    className={`flex min-h-11 items-center gap-2 rounded-full border px-3 text-sm ${on ? "border-ink bg-mist font-semibold" : "border-line bg-white"}`}>
                    <span className="h-5 w-5 rounded-full border border-black/15" style={{ background: c.hex }} aria-hidden />{c.name}
                  </button>
                );
              })}
              {!allColours && colourList.top.length > 0 && colourList.rest.length > 0 && (
                <button type="button" onClick={() => setAllColours(true)} className="min-h-11 rounded-full px-3 text-sm text-neel underline">All colours</button>
              )}
            </div>
          </fieldset>
          <div className="grid grid-cols-2 gap-3">
            {text("price", "Price (₹)", { inputMode: "decimal", required: true, placeholder: "24500", onBlur: (e) => setField("price", cleanMoney(e.target.value)) })}
            {text("compare_at_price", "Was price (₹)", { inputMode: "decimal", onBlur: (e) => setField("compare_at_price", cleanMoney(e.target.value)) }, "Optional")}
          </div>
          <div>
            <label htmlFor="description" className="text-sm font-medium">Description</label>
            <textarea id="description" rows={5} className="field-input mt-1" value={form.description} maxLength={10000} disabled={!editable}
              aria-invalid={!!fieldError("description")} onChange={(e) => setField("description", e.target.value)} />
            <p className="text-xs text-muted">{form.description.trim().length}/40 letters minimum. Only describe what you can see or have confirmed.</p>
          </div>
        </section>

        <details className="rounded-lg border border-line bg-white p-4">
          <summary className="min-h-11 cursor-pointer py-2 font-semibold">More details (optional)</summary>
          <div className="mt-3 grid gap-4 sm:grid-cols-2">
            {text("weave_type", "Weave type", { list: "recent-weaves", placeholder: "e.g. Korvai" })}
            {text("border_type", "Border", { list: "recent-borders", placeholder: "e.g. temple border" })}
            <datalist id="recent-weaves">{recent?.weave_types.map((w) => <option key={w} value={w} />)}</datalist>
            <datalist id="recent-borders">{recent?.border_types.map((w) => <option key={w} value={w} />)}</datalist>
            {text("pallu_details", "Pallu")}
            {text("zari_details", "Zari", { placeholder: "e.g. gold-tested zari" })}
            {text("occasion", "Occasion", { list: "occasions" })}
            <datalist id="occasions">{[...new Set([...(recent?.occasions ?? []), ...OCCASIONS])].map((o) => <option key={o} value={o} />)}</datalist>
            {text("short_description", "One-line summary", { maxLength: 300 })}
            <div className="grid grid-cols-2 gap-3">
              {text("length_m", "Length (m)", { inputMode: "decimal" })}
              {text("width_m", "Width (m)", { inputMode: "decimal" })}
            </div>
            <div>
              <label htmlFor="availability" className="text-sm font-medium">Availability</label>
              <select id="availability" className="field-input mt-1 min-h-11" value={form.availability} disabled={!editable}
                onChange={(e) => setField("availability", e.target.value as Availability)}>
                <option value="in_stock">Ready to ship</option>
                <option value="made_to_order">Woven to order</option>
                <option value="out_of_stock">Sold out</option>
              </select>
            </div>
            <label className="flex min-h-11 items-center gap-3 text-sm font-medium">
              <input type="checkbox" className="h-5 w-5 accent-rani" checked={form.has_blouse_piece} disabled={!editable}
                onChange={(e) => setField("has_blouse_piece", e.target.checked)} />
              Includes blouse piece
            </label>
            {form.has_blouse_piece && text("blouse_description", "Blouse piece", { placeholder: "e.g. 0.8 m running blouse" })}
            <div className="sm:col-span-2">
              <label htmlFor="care_instructions" className="text-sm font-medium">Care instructions</label>
              <textarea id="care_instructions" rows={2} className="field-input mt-1" value={form.care_instructions} disabled={!editable}
                onChange={(e) => setField("care_instructions", e.target.value)} />
            </div>
            {text("tags", "Tags", {}, "Comma separated")}
            {text("region", "Weaving region", {}, "Shown on the store only after an admin verifies origin")}
            {form.variants.length > 0 && (
              <p className="text-sm text-muted sm:col-span-2">Options: {form.variants.map((v) => v.name).join(", ")}. An admin can change options during review.</p>
            )}
          </div>
        </details>

        {product && (
          <section className="rounded-lg border border-line bg-white p-4">
            <h2 className="font-sans text-base font-semibold">{missing.length ? "Before you can submit" : "Ready to submit"}</h2>
            {missing.length ? (
              <ul className="mt-2 space-y-1 text-sm">{missing.map((m) => <li key={m.field + m.message} className="flex gap-2"><span aria-hidden className="text-rani">•</span>{m.message}</li>)}</ul>
            ) : <p className="mt-1 text-sm text-parrot">Everything required is filled in (as last saved).</p>}
          </section>
        )}

        {product && (
          <section className="rounded-lg border border-line bg-white p-4">
            <h2 className="font-sans text-base font-semibold">Messages and history</h2>
            {product.allowed_actions.includes("comment") && (
              <div className="mt-2">
                <label htmlFor="reply" className="text-sm font-medium">Message to the reviewer</label>
                <textarea id="reply" rows={2} className="field-input mt-1" value={comment} maxLength={4000} onChange={(e) => setComment(e.target.value)} />
                <button type="button" disabled={acting || !comment.trim()} onClick={() => act("comment")}
                  className="mt-2 min-h-11 rounded-md border border-line px-4 text-sm font-semibold disabled:opacity-50">Send message</button>
              </div>
            )}
            <ol className="mt-3 space-y-2 border-l-2 border-line pl-3 text-sm">
              {product.reviews.map((r) => (
                <li key={r.id}>
                  <p><strong>{r.author?.full_name ?? "System"}</strong> <span className="text-muted">{r.action.replace(/_/g, " ")}</span></p>
                  {r.comment && <p className="whitespace-pre-line rounded bg-mist px-2 py-1">{r.comment}</p>}
                  <p className="text-xs text-muted">{dateTime(r.created_at)}</p>
                </li>
              ))}
            </ol>
          </section>
        )}
      </div>

      <div className="sticky bottom-0 z-10 -mx-4 mt-4 border-t border-line bg-white/95 px-4 pb-[max(0.75rem,env(safe-area-inset-bottom))] pt-2 backdrop-blur sm:-mx-0 sm:rounded-t-lg">
        <div className="mb-1"><ErrorNote error={actionError} /></div>
        <div className="flex items-center gap-2">
          <p role="status" aria-live="polite" className={`min-w-0 flex-1 text-sm ${status.tone}`}>
            {status.text}
            {photosPending > 0 && <span className="block text-xs text-muted">{photosPending} photo{photosPending > 1 ? "s" : ""} not uploaded yet</span>}
          </p>
          {editable && (
            <button type="button" onClick={() => void d.flush()} disabled={d.state === "saving" || d.state === "conflict"}
              className="min-h-12 rounded-md border border-line bg-white px-4 text-sm font-semibold disabled:opacity-50">
              {d.state === "error" || d.state === "offline" ? "Retry" : "Save"}
            </button>
          )}
          {product?.allowed_actions.includes("submit") && (
            <button type="button" onClick={() => act("submit")} disabled={acting || d.state === "conflict"}
              className="min-h-12 rounded-md bg-ink px-4 text-sm font-semibold text-white disabled:opacity-50">
              {product.status === "changes_requested" ? "Resubmit" : "Submit"}
            </button>
          )}
          {product?.allowed_actions.includes("reopen") && (
            <button type="button" onClick={() => act("reopen")} disabled={acting}
              className="min-h-12 rounded-md bg-ink px-4 text-sm font-semibold text-white disabled:opacity-50">Reopen as draft</button>
          )}
        </div>
      </div>
    </div>
  );
}
