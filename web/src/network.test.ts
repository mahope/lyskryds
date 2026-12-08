import { test } from "node:test";
import assert from "node:assert/strict";
import { waitForHealth, routeRequest, RouteError } from "./network.ts";

test("health forsøges igen med begrænset eksponentiel ventetid", async () => {
  const delays: number[] = [];
  const states: boolean[] = [];
  const statuses = [503, 503, 503, 503, 503, 503, 200];
  await waitForHealth(
    () => states.push(true),
    async () => new Response(null, { status: statuses.shift()! }),
    async (ms) => { delays.push(ms); },
  );
  assert.deepEqual(delays, [1000, 2000, 4000, 8000, 16000, 16000]);
  assert.equal(states.length, 6);
  assert.equal(statuses.length, 0);
});

test("health kan komme sig efter netværksfejl", async () => {
  let calls = 0;
  await waitForHealth(() => {}, async () => {
    if (++calls === 1) throw new TypeError("offline");
    return new Response(null, { status: 200 });
  }, async () => {});
  assert.equal(calls, 2);
});

test("routeRequest skelner serverfejl fra manglende rute", async () => {
  await assert.rejects(routeRequest("/api/rute", async () => new Response("fejl", { status: 500 })),
    (e) => e instanceof RouteError && e.kind === "server");
  await assert.rejects(routeRequest("/api/rute", async () => Response.json(
    { detail: "Ingen rute fundet mellem de to punkter" }, { status: 422 })),
    (e) => e instanceof RouteError && e.kind === "no-route");
  assert.deepEqual(await routeRequest("/api/rute", async () => Response.json({ ok: true })), { ok: true });
});

test("routeRequest afbryder et langsomt svar med AbortController", async () => {
  let signal: AbortSignal | null | undefined;
  await assert.rejects(routeRequest("/api/rute", async (_, init) => {
    signal = init?.signal;
    return new Promise((_, reject) => signal!.addEventListener("abort", () => reject(signal!.reason)));
  }, 5), (e) => e instanceof RouteError && e.kind === "timeout");
  assert.equal(signal?.aborted, true);
});

test("timeout gælder også mens svaret læses", async () => {
  await assert.rejects(routeRequest("/api/rute", async (_, init) => {
    const signal = init!.signal!;
    return new Response(new ReadableStream({
      start(controller) {
        signal.addEventListener("abort", () => controller.error(signal.reason));
      },
    }));
  }, 5), (e) => e instanceof RouteError && e.kind === "timeout");
});

test("health skelner opvarmning, HTTP-fejl og manglende forbindelse under retry", async () => {
  const states: unknown[] = [];
  const statuses = [503, 404, 403, 500, null, 200];
  await waitForHealth((state) => states.push(state), async () => {
    const status = statuses.shift();
    if (status === null) throw new TypeError("offline");
    return new Response(null, { status });
  }, async () => {});
  assert.deepEqual(states, [
    "warming", "error", "error", "error", "connection",
  ]);
});
