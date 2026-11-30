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

// A hung backend must not hang page renders forever, but the production API sleeps
// when idle (free hosting) and its first request can take 30-60 s, so server
// renders wait longer there. API_SERVER_TIMEOUT_MS overrides the server value.
const DEFAULT_SERVER_TIMEOUT_MS = process.env.NODE_ENV === "production" ? 25_000 : 8_000;
const BROWSER_TIMEOUT_MS = 20_000;
const UPLOAD_TIMEOUT_MS = 120_000;

/** Server-render timeout: API_SERVER_TIMEOUT_MS when it is a positive number, else the default. */
export function serverTimeoutMs(env: string | undefined = process.env.API_SERVER_TIMEOUT_MS): number {
  const value = Number(env);
  return Number.isFinite(value) && value > 0 ? value : DEFAULT_SERVER_TIMEOUT_MS;
}

function timeoutFor(opts: RequestOptions): number {
  if (opts.timeoutMs) return opts.timeoutMs;
  if (opts.form) return UPLOAD_TIMEOUT_MS;
  return typeof window === "undefined" ? serverTimeoutMs() : BROWSER_TIMEOUT_MS;
}

const GATEWAY_ERRORS = new Set([502, 503, 504]);

/** GET without a body is safe to repeat; anything that writes is never retried automatically. */
function retryable(opts: RequestOptions, body: BodyInit | undefined): boolean {
  return (opts.method ?? "GET").toUpperCase() === "GET" && body === undefined;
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
  const method = opts.method ?? (body ? "POST" : "GET");
  // A sleeping or restarting backend often fails the first connection: retry a GET once.
  const attempts = retryable(opts, body) ? 2 : 1;
  let res: Response | undefined;
  for (let attempt = 1; !res; attempt++) {
    const timeout = AbortSignal.timeout(timeoutFor(opts));
    const signal = opts.signal ? AbortSignal.any([opts.signal, timeout]) : timeout;
    try {
      res = await fetch(`${base()}${path}`, { method, headers, body, cache: "no-store", signal });
      // Gateway errors while the host starts the service: worth one more try.
      if (attempt < attempts && GATEWAY_ERRORS.has(res.status)) res = undefined;
    } catch (err) {
      if (opts.signal?.aborted) throw err;
      const timedOut = timeout.aborted;
      if (!timedOut && (err as Error).name === "AbortError") throw err;
      if (attempt < attempts) continue;
      throw timedOut
        ? new ApiError(0, "timeout", "The Handlooms server is taking too long to respond. Please try again.")
        : new ApiError(0, "network_error", "Can't reach the Handlooms server right now. Please try again.");
    }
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
