/**
 * The production API runs on a free host that sleeps after a quiet spell; the
 * first request then takes 30-60 s. The error page uses this to wait for it.
 */

export type WaitOptions = {
  signal?: AbortSignal;
  /** Give up after this many milliseconds in total. */
  deadlineMs?: number;
  /** Pause between health checks. */
  intervalMs?: number;
  /** Timeout of one health check. */
  requestTimeoutMs?: number;
  url?: string;
};

function sleep(ms: number, signal?: AbortSignal): Promise<void> {
  return new Promise((resolve) => {
    const timer = setTimeout(resolve, ms);
    signal?.addEventListener("abort", () => {
      clearTimeout(timer);
      resolve();
    }, { once: true });
  });
}

/** One health check: true when the API answers and its database is connected. */
export async function backendHealthy(url = "/api/health", timeoutMs = 20_000, signal?: AbortSignal): Promise<boolean> {
  const timeout = AbortSignal.timeout(timeoutMs);
  try {
    const res = await fetch(url, { cache: "no-store", signal: signal ? AbortSignal.any([signal, timeout]) : timeout });
    if (!res.ok) return false;
    const body = (await res.json()) as { status?: string } | null;
    return body?.status === "healthy";
  } catch {
    return false;
  }
}

/** Polls the health endpoint until it is healthy (true) or the deadline passes / signal aborts (false). */
export async function waitForBackend(o: WaitOptions = {}): Promise<boolean> {
  const deadline = Date.now() + (o.deadlineMs ?? 90_000);
  while (!o.signal?.aborted) {
    if (await backendHealthy(o.url, o.requestTimeoutMs ?? 20_000, o.signal)) return true;
    if (o.signal?.aborted || Date.now() + (o.intervalMs ?? 3_000) >= deadline) return false;
    await sleep(o.intervalMs ?? 3_000, o.signal);
  }
  return false;
}
