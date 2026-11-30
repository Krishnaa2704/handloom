// Unit tests for the API client's cold-start handling (run: npm test).
// Node strips the TypeScript types from src/lib/api.ts when it is imported.
import assert from "node:assert/strict";
import { afterEach, test } from "node:test";

import { api, ApiError, serverTimeoutMs } from "../src/lib/api.ts";

const realFetch = globalThis.fetch;
afterEach(() => {
  globalThis.fetch = realFetch;
});

function json(status, body) {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

function mockFetch(...outcomes) {
  const calls = [];
  globalThis.fetch = async (url, init) => {
    calls.push({ url, init });
    const next = outcomes.shift();
    if (next instanceof Error) throw next;
    return typeof next === "function" ? next(init) : next;
  };
  return calls;
}

test("server timeout comes from API_SERVER_TIMEOUT_MS when valid", () => {
  assert.equal(serverTimeoutMs("30000"), 30000);
  const fallback = serverTimeoutMs(undefined);
  assert.ok(fallback === 8000 || fallback === 25000);
  assert.equal(serverTimeoutMs("nonsense"), fallback);
  assert.equal(serverTimeoutMs("0"), fallback);
});

test("a GET is retried once after a network error", async () => {
  const calls = mockFetch(new TypeError("fetch failed"), json(200, { ok: true }));
  assert.deepEqual(await api("/site"), { ok: true });
  assert.equal(calls.length, 2);
});

test("a GET is retried once after a gateway error while the backend wakes up", async () => {
  const calls = mockFetch(json(503, {}), json(200, { ok: 1 }));
  assert.deepEqual(await api("/products"), { ok: 1 });
  assert.equal(calls.length, 2);
});

test("a GET is retried once after a timeout, then reports the timeout", async () => {
  const hang = (init) =>
    new Promise((_, reject) => init.signal.addEventListener("abort", () => reject(init.signal.reason)));
  const calls = mockFetch(hang, hang);
  // AbortSignal.timeout does not keep the process alive; this timer does.
  const keepAlive = setInterval(() => {}, 1000);
  try {
    await assert.rejects(api("/site", { timeoutMs: 20 }), (err) => err instanceof ApiError && err.code === "timeout");
  } finally {
    clearInterval(keepAlive);
  }
  assert.equal(calls.length, 2);
});

test("a GET that keeps failing reports a customer-friendly network error", async () => {
  mockFetch(new TypeError("fetch failed"), new TypeError("fetch failed"));
  await assert.rejects(api("/site"), (err) => {
    assert.ok(err instanceof ApiError);
    assert.equal(err.status, 0);
    assert.equal(err.code, "network_error");
    assert.doesNotMatch(err.message, /backend/i);
    return true;
  });
});

test("writes are never retried", async () => {
  const calls = mockFetch(new TypeError("fetch failed"), json(200, {}));
  await assert.rejects(api("/enquiries", { body: { name: "A" } }), (err) => err.code === "network_error");
  assert.equal(calls.length, 1);
});

test("a 4xx answer is not retried", async () => {
  const calls = mockFetch(json(404, { error: { code: "not_found", message: "No such saree" } }), json(200, {}));
  await assert.rejects(api("/products/x"), (err) => err.status === 404 && err.code === "not_found");
  assert.equal(calls.length, 1);
});

test("a caller's own abort is passed through without retry", async () => {
  const controller = new AbortController();
  const calls = mockFetch((init) => {
    controller.abort();
    return Promise.reject(init.signal.reason);
  });
  await assert.rejects(api("/site", { signal: controller.signal }), (err) => err.name === "AbortError");
  assert.equal(calls.length, 1);
});
