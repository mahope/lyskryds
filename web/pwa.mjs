import { randomUUID } from "node:crypto";
import { readdirSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";

export function workerSource(version, paths) {
  return `const CACHE = ${JSON.stringify("lyskryds-" + version)};
const SHELL = ${JSON.stringify(paths)};
const STATIC = new Set(SHELL);
const PAGES = new Set(["/", "/index.html", "/indsigt", "/indsigt.html", "/om", "/om.html"]);

self.addEventListener("install", event => {
  event.waitUntil(caches.open(CACHE).then(cache => cache.addAll(SHELL)).then(() => self.skipWaiting()));
});
self.addEventListener("activate", event => {
  event.waitUntil(caches.keys().then(keys => Promise.all(keys
    .filter(key => key.startsWith("lyskryds-") && key !== CACHE)
    .map(key => caches.delete(key)))).then(() => self.clients.claim()));
});
self.addEventListener("fetch", event => {
  const url = new URL(event.request.url);
  if (event.request.method !== "GET" || url.origin !== self.location.origin) return;
  // Kun kendte sider og byggeartefakter. API, data og kortfliser går uden om.
  if (event.request.mode === "navigate" && PAGES.has(url.pathname)) {
    event.respondWith(fetch(event.request).catch(() =>
      caches.open(CACHE).then(cache => cache.match("/offline.html"))));
  } else if (STATIC.has(url.pathname) && !url.search) {
    event.respondWith(caches.open(CACHE).then(cache =>
      cache.match(url.pathname)).then(response => response || fetch(event.request)));
  }
});
`;
}

export function pwa() {
  return {
    name: "lyskryds-pwa",
    apply: "build",
    writeBundle(options) {
      const dir = resolve(options.dir ?? "dist");
      const paths = readdirSync(dir, { recursive: true, withFileTypes: true })
        .filter(file => file.isFile())
        .map(file => "/" + resolve(file.parentPath, file.name).slice(dir.length + 1))
        .filter(path => !path.endsWith(".br"))
        .filter(path => /^\/(assets\/|icons\/)/.test(path) ||
          ["/index.html", "/indsigt.html", "/om.html", "/offline.html", "/manifest.webmanifest"].includes(path))
        .sort();
      writeFileSync(resolve(dir, "sw.js"), workerSource(randomUUID(), paths));
    },
  };
}
