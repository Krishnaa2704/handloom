/** One typed client for every backend call. */

export type ErrorDetail = { field: string; message: string };

export class ApiError extends Error {
  constructor(
    public status: number,
    public code: string,
    message: string,
    public details: unknown = null,
  ) {
    super(message);
  }
  get fieldErrors(): ErrorDetail[] {
    return Array.isArray(this.details) ? (this.details as ErrorDetail[]) : [];
  }
}

const SERVER_BASE = process.env.BACKEND_INTERNAL_URL ?? "http://localhost:8000";

function base() {
  return typeof window === "undefined" ? SERVER_BASE : "/api";
}

export type RequestOptions = {
  method?: string;
  body?: unknown;
  form?: FormData;
  token?: string | null;
  signal?: AbortSignal;
  /** Milliseconds before the request is abandoned. Defaults depend on where it runs. */
  timeoutMs?: number;
  /** Extra request headers, e.g. Idempotency-Key. */
  headers?: Record<string, string>;
};

// A hung backend must not hang page renders: server renders give up quickly and
// show an error state; photo uploads from phones get much longer.
const SERVER_TIMEOUT_MS = 8_000;
const BROWSER_TIMEOUT_MS = 20_000;
const UPLOAD_TIMEOUT_MS = 120_000;

function timeoutFor(opts: RequestOptions): number {
  if (opts.timeoutMs) return opts.timeoutMs;
  if (opts.form) return UPLOAD_TIMEOUT_MS;
  return typeof window === "undefined" ? SERVER_TIMEOUT_MS : BROWSER_TIMEOUT_MS;
}

export async function api<T>(path: string, opts: RequestOptions = {}): Promise<T> {
  const headers: Record<string, string> = { ...opts.headers };
  if (opts.token) headers.Authorization = `Bearer ${opts.token}`;
  let body: BodyInit | undefined;
  if (opts.form) body = opts.form;
  else if (opts.body !== undefined) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(opts.body);
  }
  const timeout = AbortSignal.timeout(timeoutFor(opts));
  const signal = opts.signal ? AbortSignal.any([opts.signal, timeout]) : timeout;
  let res: Response;
  try {
    res = await fetch(`${base()}${path}`, {
      method: opts.method ?? (body ? "POST" : "GET"),
      headers,
      body,
      cache: "no-store",
      signal,
    });
  } catch (err) {
    if (timeout.aborted && !opts.signal?.aborted) {
      throw new ApiError(0, "timeout", "The Handlooms server is taking too long to respond. Please try again.");
    }
    if ((err as Error).name === "AbortError") throw err;
    throw new ApiError(0, "network_error", "Can't reach the Handlooms server. Check that the backend is running.");
  }
  if (res.status === 204) return undefined as T;
  const text = await res.text();
  let data: unknown = null;
  try {
    data = text ? JSON.parse(text) : null;
  } catch {
    data = null;
  }
  if (!res.ok) {
    const err = (data as { error?: { code: string; message: string; details: unknown } } | null)?.error;
    throw new ApiError(
      res.status,
      err?.code ?? "http_error",
      err?.message ?? (res.status >= 500 ? "The server had a problem. Try again shortly." : "Request failed"),
      err?.details ?? null,
    );
  }
  return data as T;
}

/** Media paths from the API ("/media/...") are served through the /api proxy. */
export function mediaUrl(path: string | null | undefined): string | null {
  return path ? `/api${path}` : null;
}

export function qs(params: Record<string, string | number | boolean | null | undefined>): string {
  const sp = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v !== undefined && v !== null && v !== "") sp.set(k, String(v));
  }
  const s = sp.toString();
  return s ? `?${s}` : "";
}
