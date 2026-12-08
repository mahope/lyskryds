import type { StyleSpecification } from "maplibre-gl";

export type ThemePreference = "auto" | "light" | "dark";
export type Theme = "light" | "dark";

export function preference(value: string | null): ThemePreference {
  return value === "light" || value === "dark" ? value : "auto";
}

export function resolveTheme(value: ThemePreference, systemDark: boolean): Theme {
  return value === "auto" ? (systemDark ? "dark" : "light") : value;
}

const KEY = "lyskryds-theme";
export function setupTheme(onChange: (theme: Theme) => void = () => {}) {
  const media = matchMedia("(prefers-color-scheme: dark)");
  const select = document.querySelector<HTMLSelectElement>("#theme");
  let selected: ThemePreference = "auto";
  try { selected = preference(localStorage.getItem(KEY)); } catch { /* lager kan være blokeret */ }
  let current: Theme | undefined;
  function apply() {
    if (select) select.value = selected;
    const theme = resolveTheme(selected, media.matches);
    if (theme === current) return;
    current = theme;
    document.documentElement.dataset.theme = theme;
    document.querySelector('meta[name="theme-color"]')?.setAttribute("content", theme === "dark" ? "#191e26" : "#ffffff");
    onChange(theme);
  }
  select?.addEventListener("change", () => {
    selected = preference(select.value);
    try { localStorage.setItem(KEY, selected); } catch { /* behold valget i sessionen */ }
    apply();
  });
  media.addEventListener("change", apply);
  window.addEventListener("storage", (event) => {
    if (event.key === KEY || event.key === null) {
      selected = preference(event.newValue);
      apply();
    }
  });
  apply();
  return current!;
}

export const STYLE_URL = {
  light: "https://tiles.openfreemap.org/styles/positron",
  dark: "https://tiles.openfreemap.org/styles/dark",
};

async function fetchStyle(theme: Theme, signal: AbortSignal): Promise<StyleSpecification> {
  const response = await fetch(STYLE_URL[theme], { signal });
  if (!response.ok) throw new Error("Kortstilen kunne ikke hentes");
  return response.json();
}

// Hent stilen før MapLibre ændres, så den gamle stil virker under et udfald.
export function createStyleSwitcher(
  apply: (theme: Theme, style: StyleSpecification) => void,
  load = fetchStyle,
  retryDelay = 3000,
) {
  let pending: AbortController | undefined;
  return async (theme: Theme) => {
    pending?.abort();
    const request = pending = new AbortController();
    while (!request.signal.aborted) {
      let style: StyleSpecification;
      try {
        style = await load(theme, request.signal);
      } catch {
        if (!request.signal.aborted) await new Promise(resolve => setTimeout(resolve, retryDelay));
        continue;
      }
      if (!request.signal.aborted) apply(theme, style);
      return;
    }
  };
}

const OWN_SOURCES = new Set(["islands", "signals", "opland", "route", "route-signals"]);
// Ø-farverne er uden signalrød og rutegrøn; den mørke stil får lysere nuancer.
const PALETTES = {
  light: ["#e07b00", "#7b3fc4", "#0a8fb0", "#c2367a", "#a88400", "#2f55d4", "#8a5a2b", "#3d8f86"],
  dark: ["#ff9d40", "#be92ff", "#51cbed", "#f58ac0", "#e6c54c", "#809dff", "#dbab79", "#71c8bd"],
};
export function islandColor(theme: Theme) {
  const stub = theme === "dark" ? "#747d89" : "#a3a9b2";
  return ["case", ["==", ["get", "id"], -1], stub, ["==", ["get", "id"], 0],
    theme === "dark" ? "#91a7c4" : "#7d93b0",
    ["match", ["get", "c"], ...PALETTES[theme].flatMap((col, i) => [i, col]), stub]] as any;
}

// MapLibres style-diff bevarer kildernes aktuelle data og lagets tilstand.
export function keepOverlays(previous: StyleSpecification | undefined, next: StyleSpecification, theme: Theme): StyleSpecification {
  const sources = { ...next.sources };
  for (const [id, source] of Object.entries(previous?.sources ?? {}))
    if (OWN_SOURCES.has(id)) sources[id] = source;
  const layers = (previous?.layers ?? []).filter(l => "source" in l && OWN_SOURCES.has(l.source));
  const overlays = layers.map(layer => themeLayer(layer, theme));
  return { ...next, sources, layers: [...next.layers, ...overlays] };
}

export function themeLayer(layer: StyleSpecification["layers"][number], theme: Theme): StyleSpecification["layers"][number] {
  if (layer.type !== "line") return layer;
  const color = layer.id === "islands" ? islandColor(theme)
    : layer.id === "island-sel" || layer.id === "opland" ? (theme === "dark" ? "#e2e8f0" : "#14171c")
    : layer.id === "opland-casing" ? (theme === "dark" ? "#14171c" : "#ffffff")
    : layer.id === "route-free" ? (theme === "dark" ? "#26b978" : "#0a7a45")
    : undefined;
  return color === undefined ? layer : { ...layer, paint: { ...layer.paint, "line-color": color } };
}
