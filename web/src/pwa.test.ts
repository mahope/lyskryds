import assert from "node:assert/strict";
import { test } from "node:test";
import { runInNewContext } from "node:vm";
import { workerSource } from "../pwa.mjs";

for (const version of ["ny", "nyere"]) {
  test(`offline-skal ${version} er versionsbundet og cacher kun eksplicitte statiske filer`, async () => {
    const handlers = new Map();
    const added: string[] = [];
    const deleted: string[] = [];
    const opened: string[] = [];
    const cacheName = "lyskryds-" + version;
    const cache = { addAll: async (paths: string[]) => added.push(...paths),
      match: async (path: string) => path };
    runInNewContext(workerSource(version, ["/index.html", "/offline.html", "/assets/main-abc.js"]), {
      self: { location: { origin: "https://lokal.test" }, addEventListener: (name, fn) => handlers.set(name, fn),
        clients: { claim: async () => {} }, skipWaiting: async () => {} },
      caches: { open: async (name: string) => { opened.push(name); return cache; },
        keys: async () => ["lyskryds-gammel", cacheName, "anden"],
        delete: async (name: string) => deleted.push(name) },
      fetch: async () => { throw new Error("offline"); }, URL,
    });
    let pending: Promise<unknown> | undefined;
    const waitUntil = (p: Promise<unknown>) => { pending = p; };
    handlers.get("install")({ waitUntil });
    await pending;
    assert.deepEqual(opened, [cacheName]);
    assert.deepEqual(added, ["/index.html", "/offline.html", "/assets/main-abc.js"]);
    handlers.get("activate")({ waitUntil });
    await pending;
    assert.deepEqual(deleted, ["lyskryds-gammel"]);
    const request = (url: string, mode = "cors", method = "GET") => {
      pending = undefined;
      handlers.get("fetch")({ request: { url, mode, method }, respondWith: waitUntil });
      return pending;
    };
    for (const url of ["/api/route", "/data/signals.geojson", "/assets/ukendt.js", "/api/health?x=1"]) {
      assert.equal(request("https://lokal.test" + url), undefined);
      assert.equal(request("https://lokal.test" + url, "navigate"), undefined);
    }
    assert.equal(request("https://tiles.openfreemap.org/assets/main-abc.js"), undefined);
    assert.equal(request("https://lokal.test/assets/main-abc.js", "cors", "POST"), undefined);
    assert.equal(await request("https://lokal.test/assets/main-abc.js"), "/assets/main-abc.js");
    assert.equal(await request("https://lokal.test/?fra=1", "navigate"), "/offline.html");
    assert.deepEqual(opened, [cacheName, cacheName, cacheName]);
  });
}
