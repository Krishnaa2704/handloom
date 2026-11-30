// Unit tests for the "shop is waking up" health polling (run: npm test).
import assert from "node:assert/strict";
import { afterEach, test } from "node:test";

import { backendHealthy, waitForBackend } from "../src/lib/wake.ts";

const realFetch = globalThis.fetch;
afterEach(() => {
  globalThis.fetch = realFetch;
});

const health = (status, body) => new Response(JSON.stringify(body), { status });

test("healthy only when the API answers and the database is connected", async () => {
  globalThis.fetch = async () => health(200, { status: "healthy" });
  assert.equal(await backendHealthy(), true);
  globalThis.fetch = async () => health(200, { status: "degraded" });
  assert.equal(await backendHealthy(), false);
  globalThis.fetch = async () => health(503, {});
  assert.equal(await backendHealthy(), false);
  globalThis.fetch = async () => {
    throw new TypeError("fetch failed");
  };
  assert.equal(await backendHealthy(), false);
});

test("waits until the sleeping API wakes up", async () => {
  const answers = [new TypeError("fetch failed"), health(502, {}), health(200, { status: "healthy" })];
  let calls = 0;
  globalThis.fetch = async () => {
    calls += 1;
    const next = answers.shift();
    if (next instanceof Error) throw next;
    return next;
  };
  assert.equal(await waitForBackend({ intervalMs: 5, deadlineMs: 5_000 }), true);
  assert.equal(calls, 3);
});

test("gives up after the deadline", async () => {
  globalThis.fetch = async () => health(503, {});
  const started = Date.now();
  assert.equal(await waitForBackend({ intervalMs: 10, deadlineMs: 50 }), false);
  assert.ok(Date.now() - started < 1_000);
});

test("stops when aborted", async () => {
  const controller = new AbortController();
  globalThis.fetch = async () => {
    controller.abort();
    return health(503, {});
  };
  assert.equal(await waitForBackend({ signal: controller.signal, intervalMs: 10_000 }), false);
});
