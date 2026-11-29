"use client";

import { useEffect, useState } from "react";

import { useAuth } from "@/lib/auth";
import type { AIJob, Page, ProductStaff } from "@/lib/types";

import { AiJobCard } from "./AiJobCard";
import { useAction, useStaffData } from "./hooks";
import { Button, Card, ErrorNote, Field } from "./ui";

const OPTIONS = {
  model_style: [["classic", "Classic"], ["contemporary", "Contemporary"], ["bridal", "Bridal"], ["minimal", "Minimal"]],
  pose: [["standing", "Standing"], ["walking", "Walking"], ["seated", "Seated"], ["pallu_display", "Showing the pallu"]],
  background: [["studio", "Studio"], ["heritage_courtyard", "Heritage courtyard"], ["garden", "Garden"], ["temple_corridor", "Temple corridor"]],
  lighting: [["soft_daylight", "Soft daylight"], ["warm_evening", "Warm evening"], ["studio_even", "Even studio light"]],
} as const;

export function AiPanel({ product, onImagesChanged }: { product: ProductStaff; onImagesChanged: () => void }) {
  const { call } = useAuth();
  const { busy, error, run } = useAction();
  const originals = product.images.filter((i) => i.kind === "original" && i.status !== "rejected");
  const [form, setForm] = useState({ source_image_id: 0, model_style: "classic", pose: "standing", background: "studio", lighting: "soft_daylight", notes: "" });
  const jobs = useStaffData<Page<AIJob>>(`/admin/ai/jobs?product_id=${product.id}&page_size=10`);
  const sourceId = form.source_image_id || originals[0]?.id || 0;
  const active = jobs.data?.items.some((j) => j.status === "queued" || j.status === "running");
  const { reload } = jobs;

  useEffect(() => {
    if (!active) return;
    const t = setInterval(() => { reload(); onImagesChanged(); }, 2500);
    return () => clearInterval(t);
  }, [active, reload, onImagesChanged]);

  if (["archived", "rejected"].includes(product.status)) return null;

  return (
    <Card title="AI model preview">
      <p className="text-sm text-muted">
        Generates an image of a model wearing this saree from one original photo. The saree&rsquo;s colour, pattern, border, pallu and zari must stay unchanged.
        Nothing appears on the store until you approve it, and it&rsquo;s always labelled AI.
      </p>
      {originals.length === 0 ? (
        <p className="mt-3 text-sm font-medium">Upload an original photo first.</p>
      ) : (
        <form
          className="mt-4 grid gap-3 sm:grid-cols-2"
          onSubmit={(e) => {
            e.preventDefault();
            void run(async () => {
              await call("/admin/ai/generate", {
                body: { product_id: product.id, ...form, source_image_id: sourceId, notes: form.notes || null },
              });
              reload();
            });
          }}
        >
          <Field label="Source photo" className="sm:col-span-2">
            <div className="flex gap-2 overflow-x-auto">
              {originals.map((img) => (
                <button type="button" key={img.id} onClick={() => setForm({ ...form, source_image_id: img.id })}
                  className={`h-20 w-15 shrink-0 overflow-hidden rounded border-2 ${img.id === sourceId ? "border-rani" : "border-transparent"}`}
                  aria-pressed={img.id === sourceId} aria-label={`Use photo ${img.id}`}>
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img src={`/api${img.thumb_url}`} alt="" className="h-full w-full object-cover" />
                </button>
              ))}
            </div>
          </Field>
          {(Object.keys(OPTIONS) as (keyof typeof OPTIONS)[]).map((k) => (
            <Field key={k} label={k === "model_style" ? "Model style" : k[0].toUpperCase() + k.slice(1)}>
              <select className="field-input" value={form[k]} onChange={(e) => setForm({ ...form, [k]: e.target.value })}>
                {OPTIONS[k].map(([v, l]) => <option key={v} value={v}>{l}</option>)}
              </select>
            </Field>
          ))}
          <Field label="Extra direction (optional)" className="sm:col-span-2">
            <input className="field-input" maxLength={500} value={form.notes} onChange={(e) => setForm({ ...form, notes: e.target.value })} placeholder="e.g. show the pallu over the left shoulder" />
          </Field>
          <div className="sm:col-span-2"><ErrorNote error={error} /></div>
          <Button type="submit" disabled={busy} className="sm:col-span-2">{busy ? "Queuing…" : "Generate preview"}</Button>
        </form>
      )}
      {jobs.data && jobs.data.items.length > 0 && (
        <div className="mt-5 grid gap-3 md:grid-cols-2">
          {jobs.data.items.map((j) => (
            <AiJobCard key={j.id} job={j} showProduct={false} onChange={() => { reload(); onImagesChanged(); }} />
          ))}
        </div>
      )}
    </Card>
  );
}
