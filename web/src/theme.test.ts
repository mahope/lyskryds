import assert from "node:assert/strict";
import { test } from "node:test";
import { preference, resolveTheme, keepOverlays } from "./theme.ts";

test("Auto følger systemet, et manuelt valg har forrang", () => {
  assert.equal(preference("ukendt"), "auto");
  assert.equal(preference(null), "auto");
  assert.equal(resolveTheme("auto", true), "dark");
  assert.equal(resolveTheme("auto", false), "light");
  assert.equal(resolveTheme("light", true), "light");
  assert.equal(resolveTheme("dark", false), "dark");
});

test("Temaskift bevarer egne kilder, filtre, rækkefølge og synlighed", () => {
  const data = { type: "FeatureCollection", features: [{ type: "Feature", geometry: null, properties: {} }] };
  const previous = { version: 8, sources: { old: { type: "vector" }, route: { type: "geojson", data }, islands: { type: "geojson", data } },
    layers: [{ id: "old", type: "background" }, { id: "island-sel", type: "line", source: "islands", filter: ["==", ["get", "id"], 4] },
      { id: "route-free", type: "line", source: "route", layout: { visibility: "none" } }] } as const;
  const next = { version: 8, sources: {}, layers: [{ id: "new", type: "background" }] } as const;
  const result = keepOverlays(previous as any, next as any, "dark");
  assert.deepEqual(Object.keys(result.sources), ["route", "islands"]);
  assert.deepEqual(result.sources.route.data, data);
  assert.deepEqual(result.layers.map(l => l.id), ["new", "island-sel", "route-free"]);
  assert.deepEqual(result.layers[1].filter, previous.layers[1].filter);
  assert.deepEqual(result.layers[2].layout, previous.layers[2].layout);
});
