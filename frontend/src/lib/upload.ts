/**
 * Photo upload helpers for phones on patchy mobile data:
 * - shrinkPhoto(): downscale/compress in the browser before upload, keeping orientation.
 * - uploadWithProgress(): one XMLHttpRequest per photo, with upload progress, cancel and
 *   an Idempotency-Key header so a retry after a lost response never stores a second copy.
 */
import { ApiError } from "./api";

export const MAX_EDGE = 2400;
export const JPEG_QUALITY = 0.88;
const ALLOWED = ["image/jpeg", "image/png", "image/webp"];

async function decode(file: Blob): Promise<{ source: CanvasImageSource; width: number; height: number; close: () => void }> {
  if (typeof createImageBitmap === "function") {
    try {
      // "from-image" applies the EXIF rotation, so portrait phone photos stay upright.
      const bmp = await createImageBitmap(file, { imageOrientation: "from-image" });
      return { source: bmp, width: bmp.width, height: bmp.height, close: () => bmp.close() };
    } catch {
      /* fall back to <img>, which also honours EXIF orientation in current browsers */
    }
  }
  const url = URL.createObjectURL(file);
  try {
    const img = new Image();
    img.src = url;
    await img.decode();
    return { source: img, width: img.naturalWidth, height: img.naturalHeight, close: () => URL.revokeObjectURL(url) };
  } catch {
    URL.revokeObjectURL(url);
    throw new Error("This photo can't be read. Take it again with the camera or choose a JPEG.");
  }
}

/** Returns a JPEG no larger than MAX_EDGE on the long side. Small JPEGs are sent unchanged. */
export async function shrinkPhoto(file: File): Promise<{ blob: Blob; name: string }> {
  const base = (file.name || "photo").replace(/\.[^.]+$/, "") || "photo";
  const { source, width, height, close } = await decode(file);
  try {
    const scale = Math.min(1, MAX_EDGE / Math.max(width, height));
    if (scale === 1 && file.type === "image/jpeg" && file.size < 1.5 * 1024 * 1024) {
      return { blob: file, name: `${base}.jpg` };
    }
    const w = Math.round(width * scale);
    const h = Math.round(height * scale);
    const canvas = document.createElement("canvas");
    canvas.width = w;
    canvas.height = h;
    const ctx = canvas.getContext("2d");
    if (!ctx) throw new Error("This phone can't prepare the photo. Try a different browser.");
    ctx.imageSmoothingEnabled = true;
    ctx.imageSmoothingQuality = "high";
    ctx.drawImage(source, 0, 0, w, h);
    const blob = await new Promise<Blob | null>((resolve) => canvas.toBlob(resolve, "image/jpeg", JPEG_QUALITY));
    canvas.width = canvas.height = 0; // free memory on low-end phones
    if (!blob) {
      if (ALLOWED.includes(file.type)) return { blob: file, name: file.name };
      throw new Error("This photo can't be prepared for upload.");
    }
    return { blob, name: `${base}.jpg` };
  } finally {
    close();
  }
}

export function newKey(): string {
  if (typeof crypto !== "undefined" && "randomUUID" in crypto) return crypto.randomUUID();
  return `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 12)}`;
}

export type UploadHandle<T> = { promise: Promise<T>; abort: () => void };

export function uploadWithProgress<T>(opts: {
  path: string; token: string | null; blob: Blob; filename: string; key: string;
  onProgress: (fraction: number) => void; timeoutMs?: number;
}): UploadHandle<T> {
  const xhr = new XMLHttpRequest();
  const promise = new Promise<T>((resolve, reject) => {
    xhr.open("POST", `/api${opts.path}`);
    if (opts.token) xhr.setRequestHeader("Authorization", `Bearer ${opts.token}`);
    xhr.setRequestHeader("Idempotency-Key", opts.key);
    xhr.timeout = opts.timeoutMs ?? 180_000;
    xhr.upload.onprogress = (e) => e.lengthComputable && opts.onProgress(e.loaded / e.total);
    xhr.onload = () => {
      let data: unknown = null;
      try {
        data = xhr.responseText ? JSON.parse(xhr.responseText) : null;
      } catch {
        data = null;
      }
      if (xhr.status >= 200 && xhr.status < 300) return resolve(data as T);
      const err = (data as { error?: { code: string; message: string; details: unknown } } | null)?.error;
      reject(new ApiError(xhr.status, err?.code ?? "http_error",
        err?.message ?? (xhr.status >= 500 ? "The server had a problem. Try again." : "Upload failed"), err?.details ?? null));
    };
    xhr.onerror = () => reject(new ApiError(0, "network_error", "No connection. The photo was not saved."));
    xhr.ontimeout = () => reject(new ApiError(0, "timeout", "The upload took too long. The photo may not be saved; retry it."));
    xhr.onabort = () => reject(new ApiError(0, "aborted", "Upload cancelled"));
    const form = new FormData();
    form.append("file", opts.blob, opts.filename);
    xhr.send(form);
  });
  return { promise, abort: () => xhr.abort() };
}
