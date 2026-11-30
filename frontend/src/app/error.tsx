"use client";

import { useEffect, useState } from "react";

import { waitForBackend } from "@/lib/wake";

// Our API sleeps when nobody has visited for a while and takes up to a minute to
// wake. A failed page therefore waits for it and retries by itself, a couple of
// times; a page that still fails with a healthy API shows the error message.
const MAX_AUTO_RETRIES = 2;
const RETRY_WINDOW_MS = 120_000;
let autoRetries = 0;
let lastAutoRetry = 0;

function takeAutoRetry(): boolean {
  if (Date.now() - lastAutoRetry > RETRY_WINDOW_MS) autoRetries = 0;
  if (autoRetries >= MAX_AUTO_RETRIES) return false;
  autoRetries += 1;
  lastAutoRetry = Date.now();
  return true;
}

export default function ErrorPage({ error, retry }: { error: Error & { digest?: string }; retry: () => void }) {
  const [gaveUp, setGaveUp] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    const wait = takeAutoRetry() ? waitForBackend({ signal: controller.signal, deadlineMs: 90_000 }) : Promise.resolve(false);
    wait.then((awake) => {
      if (controller.signal.aborted) return;
      if (awake) retry();
      else setGaveUp(true);
    });
    return () => controller.abort();
  }, [error, retry]);

  return (
    <main className="grid min-h-screen place-items-center bg-mist px-4 text-center">
      {gaveUp ? (
        <div className="max-w-lg" role="alert">
          <h1 className="text-4xl">This page couldn&apos;t load</h1>
          <p className="mt-3 text-muted">
            Our catalogue is temporarily unavailable. Please try again in a few minutes, or contact us on WhatsApp.
          </p>
          <button
            onClick={() => {
              autoRetries = 0;
              setGaveUp(false);
              retry();
            }}
            className="mt-8 rounded-md bg-ink px-6 py-3 font-semibold text-white"
          >
            Try again
          </button>
        </div>
      ) : (
        <div className="max-w-lg" role="status" aria-live="polite">
          <span aria-hidden className="mx-auto mb-6 block h-10 w-10 animate-spin rounded-full border-4 border-ink/20 border-t-ink" />
          <h1 className="text-4xl">The shop is waking up, retrying…</h1>
          <p className="mt-3 text-muted">
            After a quiet spell this can take up to a minute. The page will load by itself; there is no need to refresh.
          </p>
        </div>
      )}
    </main>
  );
}
