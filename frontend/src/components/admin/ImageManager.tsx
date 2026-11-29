"use client";

import { useRef, useState } from "react";

import { useAuth } from "@/lib/auth";
import { mediaUrl } from "@/lib/api";
import type { ImageStaff, ProductStaff } from "@/lib/types";

import { endpoints, type Mode } from "./endpoints";
import { useAction } from "./hooks";
import { Button, Card, ErrorNote, StatusBadge } from "./ui";

export function ImageManager({ mode, product, onChange, suggestedAlt }: {
  mode: Mode; product: ProductStaff; onChange: (p: ProductStaff) => void; suggestedAlt?: Record<string, string>;
}) {
  const ep = endpoints(mode);
  const { call } = useAuth();
  const { busy, error, run } = useAction();
  const input = useRef<HTMLInputElement>(null);
  const [drag, setDrag] = useState(false);
  const images = product.images;
  const editable = product.can_edit;

  const refresh = async () => onChange(await call<ProductStaff>(ep.one(product.id)));

  const upload = (files: FileList | File[]) =>
    run(async () => {
      const form = new FormData();
      Array.from(files).forEach((f) => form.append("files", f));
      onChange(await call<ProductStaff>(ep.upload(product.id), { method: "POST", form }));
      if (input.current) input.current.value = "";
    });

  const move = (img: ImageStaff, dir: -1 | 1) =>
    run(async () => {
      const ids = images.map((i) => i.id);
      const at = ids.indexOf(img.id);
      const to = at + dir;
      if (to < 0 || to >= ids.length) return;
      [ids[at], ids[to]] = [ids[to], ids[at]];
      onChange(await call<ProductStaff>(ep.reorder(product.id), { method: "PUT", body: { image_ids: ids } }));
    });

  const patch = (img: ImageStaff, body: Record<string, string>) =>
    run(async () => {
      await call(ep.image(img.id), { method: "PATCH", body });
      await refresh();
    });

  const remove = (img: ImageStaff) =>
    run(async () => {
      if (!confirm("Remove this photo? This can't be undone.")) return;
      await call(ep.image(img.id), { method: "DELETE" });
      await refresh();
    });

  return (
    <Card title={`Photos (${images.length})`}>
      {editable && (
        <div
          onDragOver={(e) => { e.preventDefault(); setDrag(true); }}
          onDragLeave={() => setDrag(false)}
          onDrop={(e) => { e.preventDefault(); setDrag(false); if (e.dataTransfer.files.length) void upload(e.dataTransfer.files); }}
          className={`mb-4 rounded-lg border-2 border-dashed p-5 text-center ${drag ? "border-rani bg-[#fdf0f4]" : "border-line"}`}
        >
          <p className="font-medium">Drop photos here or</p>
          <input ref={input} type="file" accept="image/jpeg,image/png,image/webp" multiple className="sr-only" id={`upload-${product.id}`}
            onChange={(e) => e.target.files?.length && upload(e.target.files)} />
          <label htmlFor={`upload-${product.id}`} className="mt-2 inline-block cursor-pointer rounded-md bg-ink px-4 py-2 text-sm font-semibold text-white hover:bg-neel">
            {busy ? "Uploading…" : "Choose photos"}
          </label>
          <p className="mt-2 text-xs text-muted">JPEG, PNG or WebP, up to 8 MB, at least 300px. Add the full drape first, then close-ups of the border and pallu.</p>
        </div>
      )}
      <ErrorNote error={error} />
      {images.length === 0 ? (
        <p className="text-sm text-muted">No photos yet.</p>
      ) : (
        <ul className="grid grid-cols-2 gap-4 sm:grid-cols-3 xl:grid-cols-4">
          {images.map((img, n) => (
            <li key={img.id} className={`rounded-lg border p-2 ${img.status === "rejected" ? "border-rani/40 opacity-70" : "border-line"}`}>
              <div className="relative aspect-[3/4] overflow-hidden rounded bg-mist">
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img src={mediaUrl(img.thumb_url)!} alt={img.alt_text ?? ""} className="h-full w-full object-cover" />
                {img.kind === "ai_generated" && <span className="absolute left-1 top-1 rounded bg-ink px-1.5 py-0.5 text-[10px] font-bold text-white">AI</span>}
                {n === 0 && img.kind === "original" && <span className="absolute right-1 top-1 rounded bg-zari px-1.5 py-0.5 text-[10px] font-bold">Cover</span>}
              </div>
              <div className="mt-2 flex items-center justify-between gap-1">
                <StatusBadge status={img.status} label={img.status === "approved" ? "Visible" : img.status === "rejected" ? "Hidden" : "Pending"} />
                <span className="text-xs text-muted">{img.width}×{img.height}</span>
              </div>
              {editable && (
                <>
                  <input
                    className="field-input mt-2 !py-1 text-xs"
                    defaultValue={img.alt_text ?? ""}
                    key={`${img.id}-${suggestedAlt?.[img.id] ?? ""}`}
                    placeholder="Describe the photo"
                    aria-label="Alt text"
                    onBlur={(e) => e.target.value !== (img.alt_text ?? "") && patch(img, { alt_text: e.target.value })}
                  />
                  {suggestedAlt?.[img.id] && suggestedAlt[img.id] !== img.alt_text && (
                    <button className="mt-1 text-left text-xs text-neel underline" onClick={() => patch(img, { alt_text: suggestedAlt[img.id] })}>
                      Use suggested description
                    </button>
                  )}
                  <div className="mt-2 flex flex-wrap gap-1">
                    <Button variant="ghost" className="!px-2 !py-1" disabled={busy || n === 0} onClick={() => move(img, -1)} aria-label="Move earlier">←</Button>
                    <Button variant="ghost" className="!px-2 !py-1" disabled={busy || n === images.length - 1} onClick={() => move(img, 1)} aria-label="Move later">→</Button>
                    {mode === "admin" && img.kind === "original" && (
                      img.status === "approved"
                        ? <Button variant="ghost" className="!px-2 !py-1" disabled={busy} onClick={() => patch(img, { status: "rejected" })}>Hide photo</Button>
                        : <Button variant="ghost" className="!px-2 !py-1" disabled={busy} onClick={() => patch(img, { status: "approved" })}>Approve photo</Button>
                    )}
                    <Button variant="ghost" className="!px-2 !py-1 !text-rani" disabled={busy} onClick={() => remove(img)}>Remove</Button>
                  </div>
                </>
              )}
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}
