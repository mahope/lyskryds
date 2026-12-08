import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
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

test("Alle egne kortkilder følger med, og farverne kan skifte tilbage", () => {
  const ids = ["islands", "signals", "opland", "route", "route-signals"];
  const sources = Object.fromEntries(ids.map(id => [id, { type: "geojson", data: "/data/" + id }]));
  const prev = { version: 8, sources, layers: [
    { id: "opland", source: "opland", type: "line", paint: { "line-color": "#14171c" } },
    { id: "route-free", source: "route", type: "line", paint: { "line-color": "#0a7a45", "line-width": 5 } },
    { id: "islands", source: "islands", type: "line", paint: { "line-opacity": 0.4 } },
  ] };
  const base = { version: 8, sources: {}, layers: [] };
  const dark = keepOverlays(prev as any, base as any, "dark");
  assert.deepEqual(dark.sources, sources);
  assert.equal(dark.layers[0].paint["line-color"], "#e2e8f0");
  assert.equal(dark.layers[1].paint["line-color"], "#26b978");
  assert.equal(dark.layers[1].paint["line-width"], 5);
  assert.equal(dark.layers[2].paint["line-opacity"], 0.4);
  const light = keepOverlays(dark, base as any, "light");
  assert.equal(light.layers[0].paint["line-color"], "#14171c");
  assert.equal(light.layers[1].paint["line-color"], "#0a7a45");
});

test("Teksttokens opfylder AA-kontrast i begge temaer", () => {
  const css = readFileSync(new URL("./tokens.css", import.meta.url), "utf8");
  const [light, dark] = css.split(':root[data-theme="dark"]');
  const tokens = (s: string) => Object.fromEntries([...s.matchAll(/--([\w-]+):\s*(#[0-9a-f]{6})\b/gi)].map(m => [m[1], m[2]]));
  const luminance = (hex: string) => [1, 3, 5].map(i => parseInt(hex.slice(i, i + 2), 16) / 255)
    .map(n => n <= 0.04045 ? n / 12.92 : ((n + 0.055) / 1.055) ** 2.4)
    .reduce((sum, n, i) => sum + n * [0.2126, 0.7152, 0.0722][i], 0);
  const pairs = [
    ["ink", "paper"], ["ink-2", "paper"], ["muted", "paper"], ["muted", "wash"],
    ["go", "paper"], ["go-dark", "paper"], ["on-go", "go-button"], ["on-go", "go-button-hover"],
    ["on-amber", "amber"], ["error", "error-wash"], ["signal", "paper"], ["signal", "go-wash"], ["muted", "go-wash"],
  ];
  for (const theme of [tokens(light), { ...tokens(light), ...tokens(dark) }]) {
    for (const [fg, bg] of pairs) {
      const [hi, lo] = [luminance(theme[fg]), luminance(theme[bg])].sort((a, b) => b - a);
      assert.ok((hi + 0.05) / (lo + 0.05) >= 4.5, fg + " på " + bg);
    }
  }
});

test("Kortstilen forsøges igen efter en midlertidig netværksfejl", async () => {
  const { createStyleSwitcher } = await import("./theme.ts");
  const style = { version: 8, sources: {}, layers: [] } as const;
  let attempts = 0;
  const applied: string[] = [];
  const change = createStyleSwitcher((theme) => applied.push(theme), async () => {
    if (++attempts === 1) throw new Error("offline");
    return style as any;
  }, 0);
  await change("dark");
  assert.equal(attempts, 2);
  assert.deepEqual(applied, ["dark"]);
});

test("Et nyere temavalg vinder over en igangværende stilhentning", async () => {
  const { createStyleSwitcher } = await import("./theme.ts");
  const style = { version: 8, sources: {}, layers: [] } as any;
  let finishDark!: () => void;
  const applied: string[] = [];
  const change = createStyleSwitcher(theme => applied.push(theme), async theme => {
    if (theme === "dark") await new Promise<void>(resolve => { finishDark = resolve; });
    return style;
  }, 0);
  const dark = change("dark");
  await change("light");
  finishDark();
  await dark;
  assert.deepEqual(applied, ["light"]);
});
