"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { ApiError, mediaUrl } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { firebaseAuth } from "@/lib/firebase";
import { newKey, shrinkPhoto, uploadWithProgress, type UploadHandle } from "@/lib/upload";

import { ErrorNote, StatusBadge } from "../admin/ui";
import type { WorkerImage, WorkerProduct } from "./form";

type ItemState = "preparing" | "waiting" | "uploading" | "saved" | "failed" | "duplicate";
type Item = {
  id: string; key: string; label: string; preview: string; file: File;
  blob?: Blob; filename?: string; state: ItemState; progress: number; error?: string;
};

const MAX_PHOTOS = 20;

/**
 * Camera or gallery photos, shrunk on the phone, uploaded one at a time with progress.
 * A photo only shows "Saved" after the server confirms it. Failed photos stay on screen
 * with "Tap to retry"; each keeps its Idempotency-Key so a retry never stores a copy.
 */
export function PhotoUploader({ product, editable, onProductChange, onBusyChange }: {
  product: WorkerProduct | null; editable: boolean;
  onProductChange: (p: WorkerProduct) => void; onBusyChange?: (pending: number) => void;
}) {
  const { call } = useAuth();
  const [rawItems, setItems] = useState<Item[]>([]);
  const [error, setError] = useState<unknown>(null);
  const [busyId, setBusyId] = useState<number | null>(null);
  const active = useRef<{ id: string; handle: UploadHandle<WorkerImage> | null } | null>(null);
  const savedSinceRefresh = useRef(false);
  const camera = useRef<HTMLInputElement>(null);
  const gallery = useRef<HTMLInputElement>(null);
  const productId = product?.id ?? null;
  const images = product?.images ?? [];

  const patch = (id: string, change: Partial<Item>) => setItems((list) => list.map((i) => (i.id === id ? { ...i, ...change } : i)));

  // A photo whose answer was lost but which the server stored (its key is on the saree) shows as saved.
  const serverKeys = new Set(images.map((i) => i.upload_key).filter(Boolean));
  const items = rawItems.map((i) => (i.state === "failed" && serverKeys.has(i.key) ? { ...i, state: "saved" as const, error: undefined, progress: 1 } : i));
  const pending = items.filter((i) => ["preparing", "waiting", "uploading", "failed"].includes(i.state)).length;
  useEffect(() => onBusyChange?.(pending), [pending, onBusyChange]);

  useEffect(() => {
    if (!pending) return;
    const warn = (e: BeforeUnloadEvent) => e.preventDefault();
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [pending]);

  const add = async (files: FileList | null) => {
    if (!files?.length) return;
    const room = MAX_PHOTOS - images.length - items.filter((i) => i.state !== "duplicate" && i.state !== "saved").length;
    const chosen = Array.from(files).slice(0, Math.max(0, room));
    if (chosen.length < files.length) setError(new Error(`A saree can have at most ${MAX_PHOTOS} photos; ${files.length - chosen.length} were not added.`));
    const fresh: Item[] = chosen.map((file, n) => ({
      id: newKey(), key: newKey(), label: `Photo ${images.length + items.length + n + 1}`,
      preview: URL.createObjectURL(file), file, state: "preparing", progress: 0,
    }));
    setItems((list) => [...list, ...fresh]);
    for (const item of fresh) {
      try {
        const { blob, name } = await shrinkPhoto(item.file);
        patch(item.id, { blob, filename: name, state: "waiting" });
      } catch (e) {
        patch(item.id, { state: "failed", error: (e as Error).message });
      }
    }
  };

  // Upload the next waiting photo, one at a time (parallel uploads starve each other on mobile data).
  useEffect(() => {
    if (!productId || active.current) return;
    const next = rawItems.find((i) => i.state === "waiting" && i.blob);
    if (!next) {
      if (savedSinceRefresh.current && !rawItems.some((i) => i.state === "preparing")) {
        savedSinceRefresh.current = false;
        call<WorkerProduct>(`/worker/submissions/${productId}`).then(onProductChange).catch(() => undefined);
      }
      return;
    }
    active.current = { id: next.id, handle: null }; // claim synchronously: one upload at a time
    (async () => {
      let token: string | null = null;
      try {
        token = (await firebaseAuth().currentUser?.getIdToken()) ?? null;
      } catch {
        token = null; // the request then fails with 401 and is shown as not saved
      }
      patch(next.id, { state: "uploading", progress: 0, error: undefined });
      const handle = uploadWithProgress<WorkerImage>({
        path: `/worker/submissions/${productId}/images/upload`, token, blob: next.blob!, filename: next.filename!,
        key: next.key, onProgress: (f) => patch(next.id, { progress: f }),
      });
      active.current = { id: next.id, handle };
      try {
        await handle.promise;
        savedSinceRefresh.current = true;
        patch(next.id, { state: "saved", progress: 1 });
      } catch (e) {
        const err = e instanceof ApiError ? e : null;
        if (err?.code === "duplicate_image") patch(next.id, { state: "duplicate", error: "Already on this saree" });
        else if (err?.code === "aborted") patch(next.id, { state: "failed", error: "Cancelled. Tap retry to upload it." });
        else patch(next.id, { state: "failed", error: err?.message ?? (e as Error).message });
        // A timeout may still have reached the server: refresh so a stored photo shows up as saved.
        if (err?.status === 0) savedSinceRefresh.current = true;
      } finally {
        active.current = null;
        setItems((list) => [...list]); // wake this effect for the next photo
      }
    })();
  }, [rawItems, productId, call, onProductChange]);

  const retry = (item: Item) => patch(item.id, item.blob ? { state: "waiting", error: undefined, progress: 0 } : { state: "preparing" });
  const cancel = (item: Item) => {
    if (active.current?.id === item.id) active.current.handle?.abort();
    else patch(item.id, { state: "failed", error: "Cancelled. Tap retry to upload it." });
  };
  const dismiss = (item: Item) => {
    URL.revokeObjectURL(item.preview);
    setItems((list) => list.filter((i) => i.id !== item.id));
  };
  const clearDone = useCallback(() => {
    setItems((list) => {
      list.filter((i) => i.state === "saved" || i.state === "duplicate").forEach((i) => URL.revokeObjectURL(i.preview));
      return list.filter((i) => i.state !== "saved" && i.state !== "duplicate");
    });
  }, []);

  const move = async (img: WorkerImage, dir: -1 | 1) => {
    if (!product) return;
    const ids = images.map((i) => i.id);
    const at = ids.indexOf(img.id);
    if (at + dir < 0 || at + dir >= ids.length) return;
    [ids[at], ids[at + dir]] = [ids[at + dir], ids[at]];
    setBusyId(img.id);
    setError(null);
    try {
      onProductChange(await call<WorkerProduct>(`/worker/submissions/${product.id}/images/order`, { method: "PUT", body: { image_ids: ids } }));
    } catch (e) {
      setError(e);
    } finally {
      setBusyId(null);
    }
  };
  const remove = async (img: WorkerImage) => {
    if (!product || !confirm("Remove this photo? This can't be undone.")) return;
    setBusyId(img.id);
    setError(null);
    try {
      await call(`/worker/images/${img.id}`, { method: "DELETE" });
      onProductChange(await call<WorkerProduct>(`/worker/submissions/${product.id}`));
    } catch (e) {
      setError(e);
    } finally {
      setBusyId(null);
    }
  };

  const stateText = (i: Item) => ({
    preparing: "Preparing…",
    waiting: productId ? "Waiting to upload" : "Waits until the draft is saved",
    uploading: `Uploading ${Math.round(i.progress * 100)}%`,
    saved: "Saved",
    failed: "Not saved",
    duplicate: "Already added",
  })[i.state];

  return (
    <section aria-labelledby="photos-heading" className="rounded-lg border border-line bg-white p-4">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 id="photos-heading" className="font-sans text-base font-semibold">Photos ({images.length}/{MAX_PHOTOS})</h2>
        <p className="text-xs text-muted">Full drape first, then border and pallu close-ups.</p>
      </div>

      {editable && (
        <div className="mt-3 grid grid-cols-2 gap-2">
          <input ref={camera} type="file" accept="image/*" capture="environment" multiple className="sr-only" id="photo-camera"
            onChange={(e) => { void add(e.target.files); e.target.value = ""; }} />
          <label htmlFor="photo-camera" className="flex min-h-12 cursor-pointer items-center justify-center rounded-md bg-ink px-3 text-center text-sm font-semibold text-white hover:bg-neel focus-within:outline">
            Take photo
          </label>
          <input ref={gallery} type="file" accept="image/jpeg,image/png,image/webp,image/*" multiple className="sr-only" id="photo-gallery"
            onChange={(e) => { void add(e.target.files); e.target.value = ""; }} />
          <label htmlFor="photo-gallery" className="flex min-h-12 cursor-pointer items-center justify-center rounded-md border border-line bg-white px-3 text-center text-sm font-semibold hover:border-ink/40">
            Choose from gallery
          </label>
        </div>
      )}
      <div className="mt-3"><ErrorNote error={error} /></div>

      {items.length > 0 && (
        <div className="mt-3">
          <div className="flex items-center justify-between">
            <h3 className="font-sans text-sm font-semibold">Uploads on this phone</h3>
            {items.some((i) => i.state === "saved" || i.state === "duplicate") && (
              <button type="button" onClick={clearDone} className="min-h-11 px-2 text-sm text-neel underline">Clear finished</button>
            )}
          </div>
          <ul className="mt-1 space-y-2" aria-live="polite">
            {items.map((i) => (
              <li key={i.id} className={`flex items-center gap-3 rounded-md border p-2 ${i.state === "failed" ? "border-rani/50 bg-[#fdf0f4]" : "border-line"}`}>
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img src={i.preview} alt="" className="h-14 w-11 shrink-0 rounded object-cover" />
                <div className="min-w-0 flex-1">
                  <p className="truncate text-sm font-medium">{i.label}</p>
                  <p className={`text-xs ${i.state === "failed" ? "font-semibold text-rani-dark" : i.state === "saved" ? "font-semibold text-parrot" : "text-muted"}`}>
                    {stateText(i)}{i.error && i.state !== "duplicate" ? `: ${i.error}` : ""}
                  </p>
                  {i.state === "uploading" && (
                    <progress className="mt-1 h-1.5 w-full accent-rani" max={1} value={i.progress} aria-label={`${i.label} upload progress`} />
                  )}
                </div>
                {i.state === "uploading" && (
                  <button type="button" onClick={() => cancel(i)} className="min-h-11 min-w-11 rounded-md px-2 text-sm text-rani" aria-label={`Cancel upload of ${i.label}`}>Cancel</button>
                )}
                {i.state === "failed" && (
                  <>
                    <button type="button" onClick={() => retry(i)} className="min-h-11 rounded-md bg-ink px-3 text-sm font-semibold text-white" aria-label={`Retry upload of ${i.label}`}>Retry</button>
                    <button type="button" onClick={() => dismiss(i)} className="min-h-11 min-w-11 px-1 text-sm text-muted underline" aria-label={`Remove ${i.label} from the list`}>Drop</button>
                  </>
                )}
                {i.state === "waiting" && (
                  <button type="button" onClick={() => dismiss(i)} className="min-h-11 min-w-11 px-1 text-sm text-muted underline" aria-label={`Remove ${i.label} from the list`}>Drop</button>
                )}
              </li>
            ))}
          </ul>
        </div>
      )}

      {images.length > 0 && (
        <ul className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-4">
          {images.map((img, n) => (
            <li key={img.id} className={`rounded-lg border p-1.5 ${img.status === "rejected" ? "border-rani/40 opacity-70" : "border-line"}`}>
              <div className="relative aspect-[3/4] overflow-hidden rounded bg-mist">
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img src={mediaUrl(img.thumb_url)!} alt={img.alt_text ?? `Photo ${n + 1}`} className="h-full w-full object-cover" loading="lazy" />
                {img.kind === "ai_generated" && <span className="absolute left-1 top-1 rounded bg-ink px-1.5 py-0.5 text-[10px] font-bold text-white">AI</span>}
                {n === 0 && <span className="absolute right-1 top-1 rounded bg-zari px-1.5 py-0.5 text-[10px] font-bold">Cover</span>}
              </div>
              <div className="mt-1.5 flex items-center justify-between gap-1">
                <StatusBadge status={img.status} label={img.status === "approved" ? "Approved" : img.status === "rejected" ? "Hidden" : "Saved, in review"} />
              </div>
              {editable && (
                <div className="mt-1 grid grid-cols-3 gap-1">
                  <button type="button" disabled={busyId !== null || n === 0} onClick={() => move(img, -1)} className="min-h-11 rounded border border-line text-sm disabled:opacity-40" aria-label={`Move photo ${n + 1} earlier`}>←</button>
                  <button type="button" disabled={busyId !== null || n === images.length - 1} onClick={() => move(img, 1)} className="min-h-11 rounded border border-line text-sm disabled:opacity-40" aria-label={`Move photo ${n + 1} later`}>→</button>
                  <button type="button" disabled={busyId !== null} onClick={() => remove(img)} className="min-h-11 rounded border border-line text-xs text-rani disabled:opacity-40" aria-label={`Remove photo ${n + 1}`}>Remove</button>
                </div>
              )}
            </li>
          ))}
        </ul>
      )}
      {images.length === 0 && items.length === 0 && <p className="mt-3 text-sm text-muted">No photos yet.</p>}
    </section>
  );
}
