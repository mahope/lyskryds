import * as maplibregl from "maplibre-gl";
import workerUrl from "maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url";
maplibregl.setWorkerUrl(workerUrl);
import "maplibre-gl/dist/maplibre-gl.css";
import "@fontsource-variable/overpass";
import "./style.css";
import { setupOpland } from "./opland";
import { setupRoute } from "./route";
import { signalDetails } from "./signal";
import { parseMapHash, formatMapHash } from "./map-hash";
import { waitForHealth } from "./network";
import { REGIONS } from "./regions";
import { DEFAULT_LEVELS, tileZoomFor, tilesFor, type Levels } from "./tiles";
import { fmtKm, isMobile, islandKm, mapPadding, nf, reducedMotion, totals } from "./util";

import { setupTheme, createStyleSwitcher, STYLE_URL, islandColor, keepOverlays, themeLayer, type Theme } from "./theme";

// Vent med stilskift til de egne lag og deres interaktioner er oprettet.
let ready = false;
let theme: Theme = "light";
const switchStyle = createStyleSwitcher((next, style) => {
  map.setStyle(style, {
    transformStyle: (previous, current) => keepOverlays(previous, current, next),
  });
});
theme = setupTheme(next => {
  theme = next;
  if (ready) void switchStyle(next);
});
const initialTheme = theme;

// MapLibre skriver selv hash ved kortbevægelser, også under opstart.
const initialView = parseMapHash(location.hash);
const initialUrl = new URL(location.href);
initialUrl.hash = initialView ? formatMapHash(initialView) : "";
if (initialUrl.href !== location.href) history.replaceState(history.state, "", initialUrl);

const offline = document.getElementById("offline-status")!;
const warming = document.getElementById("warming-status")!;
const syncOffline = () => { offline.textContent = navigator.onLine ? "" : "Du er offline"; };
window.addEventListener("online", syncOffline);
window.addEventListener("offline", syncOffline);
syncOffline();

const healthy = waitForHealth((state) => {
  warming.textContent = state === "warming" ? "Kortet varmer op …"
    : state === "error" ? "Serveren meldte en fejl. Vi prøver igen automatisk."
      : "Ingen forbindelse til serveren. Vi prøver igen automatisk.";
}).then(() => { warming.textContent = ""; });

const map = new maplibregl.Map({
  container: "map",
  style: STYLE_URL[initialTheme],
  bounds: initialView ? undefined : REGIONS.danmark.bounds,
  fitBoundsOptions: { padding: mapPadding(24) },
  hash: true,
  attributionControl: false,
  locale: {
    "Map.Title": "Kort",
    "NavigationControl.ZoomIn": "Zoom ind",
    "NavigationControl.ZoomOut": "Zoom ud",
    "AttributionControl.ToggleAttribution": "Vis eller skjul kortets kilder",
    "Popup.Close": "Luk kortets infoboks",
    "Marker.Title": "Kortmarkør",
  },
  dragRotate: false,
  pitchWithRotate: false,
});
map.touchZoomRotate.disableRotation();
map.addControl(new maplibregl.NavigationControl({ showCompass: false }), "top-right");
map.addControl(new maplibregl.AttributionControl({ compact: true }), isMobile() ? "top-left" : "bottom-right");
// Kompakt kildeangivelse starter foldet ud; på mobil folder vi den sammen til (i)-knappen.
// Kilderne står også nederst i panelet.
if (isMobile())
  map.once("idle", () => document.querySelector(".maplibregl-ctrl-attrib")?.classList.remove("maplibregl-compact-show"));

// Panelet kan klappes sammen på mobil, så kortet får hele skærmen.
const toggle = document.getElementById("sheet-toggle") as HTMLButtonElement;
const body = document.getElementById("panel-body")!;
export function setSheet(open: boolean) {
  body.hidden = !open;
  toggle.setAttribute("aria-expanded", String(open));
  toggle.querySelector("span")!.textContent = open ? "Skjul" : "Vis";
}
toggle.addEventListener("click", () => setSheet(body.hidden === true));
const panel = document.getElementById("panel")!;
document.querySelector(".skip-link")!.addEventListener("click", (e) => {
  e.preventDefault(); // #panel må ikke overskrive kortets position i URL'en
  setSheet(true);
  panel.focus();
  panel.scrollTop = 0;
});
const masthead = panel.querySelector(".masthead")!;
new ResizeObserver(() => {
  panel.style.setProperty("--masthead-height", `${masthead.getBoundingClientRect().height}px`);
}).observe(masthead);

const help = document.getElementById("shortcut-help") as HTMLDialogElement;
const shortcutOpen = document.getElementById("shortcut-open")!;
const shortcutEnabled = document.getElementById("shortcut-enabled") as HTMLInputElement;
const shortcutPreference = "lyskryds:shortcuts";
try { shortcutEnabled.checked = localStorage.getItem(shortcutPreference) !== "off"; } catch { /* Lager kan være blokeret. */ }
const updateShortcutHint = () => {
  if (shortcutEnabled.checked) shortcutOpen.setAttribute("aria-keyshortcuts", "?");
  else shortcutOpen.removeAttribute("aria-keyshortcuts");
};
updateShortcutHint();
shortcutEnabled.addEventListener("change", () => {
  updateShortcutHint();
  try { localStorage.setItem(shortcutPreference, shortcutEnabled.checked ? "on" : "off"); } catch { /* Gælder stadig på siden. */ }
});
shortcutOpen.addEventListener("click", () => help.showModal());
document.addEventListener("keydown", (e) => {
  if (!shortcutEnabled.checked || e.defaultPrevented || e.ctrlKey || e.metaKey || e.altKey || e.isComposing || help.open) return;
  const target = e.target;
  if (target instanceof HTMLElement &&
      (target.isContentEditable || target.closest("input, textarea, select"))) return;
  if (e.key === "/") {
    e.preventDefault();
    setSheet(true);
    document.getElementById("fra")!.focus();
  } else if (e.key === "?") {
    e.preventDefault();
    help.showModal();
  }
});

// Hop til en region (#12); på mobil klappes panelet sammen, så kortet kan ses.
const jumpList = document.getElementById("jump-list")!;
for (const { name, bounds } of Object.values(REGIONS)) {
  const b = document.createElement("button");
  b.type = "button";
  b.textContent = name;
  b.addEventListener("click", () => {
    if (isMobile()) {
      setSheet(false);
      toggle.focus();
    }
    map.fitBounds(bounds, { padding: mapPadding(24), animate: !reducedMotion() });
  });
  jumpList.append(b);
}

const isBig = ["==", ["get", "id"], 0];
const isStub = ["==", ["get", "id"], -1];

map.once("load", async () => {
  // Første fuldt tegnede grundkort (målinger i scripts/maal-frontend.cjs).
  performance.mark("kort-klar");
  await healthy;
  map.addSource("islands", { type: "geojson", data: { type: "FeatureCollection", features: [] } });
  map.addSource("signals", { type: "geojson", data: "/data/signals.geojson" });

  map.addLayer({
    id: "islands",
    type: "line",
    source: "islands",
    layout: { "line-cap": "round", "line-join": "round" },
    paint: {
      "line-color": islandColor(initialTheme),
      "line-width": ["interpolate", ["linear"], ["zoom"],
        7, ["case", isBig, 0.6, isStub, 0.6, 1.2],
        11, ["case", isBig, 1.4, isStub, 1, 2.6],
        15, ["case", isBig, 3.5, isStub, 2.5, 6]] as any,
      "line-opacity": 0.9,
    },
  });
  map.addLayer({
    id: "island-sel",
    type: "line",
    source: "islands",
    filter: ["==", ["get", "id"], -999],
    layout: { "line-cap": "round", "line-join": "round" },
    paint: {
      "line-color": "#14171c",
      "line-width": ["interpolate", ["linear"], ["zoom"], 7, 1.6, 11, 3.2, 15, 7],
    },
  });
  // Tæthed af lyskryds på oversigtszoom (#26): tones ud, mens prikkerne tones ind
  map.addLayer({
    id: "signals-heat",
    type: "heatmap",
    source: "signals",
    maxzoom: 10.5,
    paint: {
      "heatmap-weight": 1,
      "heatmap-intensity": ["interpolate", ["linear"], ["zoom"], 5, 0.5, 9, 1.4],
      "heatmap-radius": ["interpolate", ["linear"], ["zoom"], 5, 5, 9, 16],
      // Ét rødt spor fra gennemsigtig til dyb signalrød, ikke regnbue
      "heatmap-color": ["interpolate", ["linear"], ["heatmap-density"],
        0, "rgba(212,42,47,0)", 0.15, "rgba(212,42,47,0.18)", 0.5, "rgba(212,42,47,0.5)",
        0.85, "rgba(168,28,34,0.8)", 1, "rgba(120,18,24,0.9)"],
      "heatmap-opacity": ["interpolate", ["linear"], ["zoom"], 8.5, 0.9, 10.5, 0],
    },
  });
  map.addLayer({
    id: "signals",
    type: "circle",
    source: "signals",
    minzoom: 8,
    paint: {
      "circle-opacity": ["interpolate", ["linear"], ["zoom"], 8, 0.25, 10, 1],
      "circle-stroke-opacity": ["interpolate", ["linear"], ["zoom"], 8, 0.25, 10, 1],
      "circle-color": "#d42a2f",
      "circle-stroke-color": "#ffffff",
      "circle-stroke-width": ["interpolate", ["linear"], ["zoom"], 8, 0.8, 14, 2],
      "circle-radius": ["interpolate", ["linear"], ["zoom"], 7, 2, 12, 4.5, 16, 8],
    },
  });

  const popup = new maplibregl.Popup({ closeButton: false, closeOnClick: true, maxWidth: "260px" });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") popup.remove(); });
  popup.on("close", () => map.setFilter("island-sel", ["==", ["get", "id"], -999]));
  map.getContainer().addEventListener("lyskryds:picking", () => popup.remove());
  const opland = setupOpland(map, { setSheet });
  const showPopup = (lngLat: maplibregl.LngLat, title: string, text: string, extra?: HTMLElement) => {
    const el = document.createElement("div");
    const t = document.createElement("strong");
    t.textContent = title;
    el.append(t, text);
    if (extra) el.append(extra);
    popup.setLngLat(lngLat).setDOMContent(el).addTo(map);
  };

  // Mens man vælger Fra/Til på kortet, går klikket til ruten i stedet for ø-info
  const picking = () => document.body.classList.contains("is-picking");
  map.on("click", "signals", (e) => {
    if (picking()) return;
    const feature = e.features?.[0];
    if (!feature || feature.geometry.type !== "Point") return;
    const [lon, lat] = feature.geometry.coordinates.map((c) => Number(c.toFixed(6)));
    const { href, count } = signalDetails(lon, lat, feature.properties);
    const details = document.createElement("div");
    const address = document.createElement("div");
    address.textContent = "Henter nærmeste adresse…";
    address.setAttribute("aria-live", "polite");
    const link = document.createElement("a");
    link.className = "popup-link";
    link.href = href;
    link.target = "_blank";
    link.rel = "noopener";
    link.textContent = "Se i OpenStreetMap";
    details.append(address);
    if (count) {
      const nodes = document.createElement("div");
      nodes.textContent = count;
      details.append(nodes);
    }
    details.append(link);
    showPopup(new maplibregl.LngLat(lon, lat), "Lyskryds", "", details);
    // Hvert opslag opdaterer kun sin egen popup, også hvis man klikker videre.
    fetch(`/api/punkt?p=${lon},${lat}`)
      .then((r) => r.ok ? r.json() : Promise.reject(new Error(String(r.status))))
      .then((p) => { address.textContent = p.tekst; })
      .catch(() => { address.textContent = "Nærmeste adresse kunne ikke hentes."; });
  });
  map.on("click", "islands", (e) => {
    if (picking() || map.queryRenderedFeatures(e.point, { layers: ["signals"] }).length) return;
    const p = e.features?.[0]?.properties as { id: number; km: number } | undefined;
    if (!p) return;
    if (p.id < 0) {
      showPopup(e.lngLat, "Stump mellem to lyskryds", "Et kort vejstykke, der ender i et lyskryds i begge ender.");
      return;
    }
    map.setFilter("island-sel", ["==", ["get", "id"], p.id]);
    const share = totals.km ? (p.km / totals.km) * 100 : 0;
    const shareTxt = share >= 1 ? `${nf.format(Math.round(share))} %` : "under 1 %";
    showPopup(
      e.lngLat,
      p.id === 0 ? "Den store ø" : `Ø nr. ${nf.format(p.id + 1)} af ${nf.format(totals.islands)}`,
      `${fmtKm(p.km)} vej, du kan køre rundt på uden lyskryds. Det er ${shareTxt} af alle vejene på kortet.`,
      oplandButton(e.lngLat, p.km),
    );
  });
  function oplandButton(lngLat: maplibregl.LngLat, km: number): HTMLElement {
    const b = document.createElement("button");
    b.type = "button";
    b.className = "popup-action";
    b.textContent = "Hvor langt når jeg herfra?";
    b.addEventListener("click", () => {
      popup.remove();
      opland.show(lngLat, km);
    });
    return b;
  }
  for (const layer of ["islands", "signals"]) {
    map.on("mouseenter", layer, () => { if (!picking()) map.getCanvas().style.cursor = "pointer"; });
    map.on("mouseleave", layer, () => { if (!picking()) map.getCanvas().style.cursor = ""; });
  }

  const islandsToggle = document.getElementById("show-islands") as HTMLInputElement;
  islandsToggle.addEventListener("change", () => {
    const v = islandsToggle.checked ? "visible" : "none";
    if (!islandsToggle.checked) opland.hide();
    for (const l of ["islands", "island-sel", "signals-heat", "signals", "opland-casing", "opland"]) map.setLayoutProperty(l, "visibility", v);
  });

  islandsToggle.disabled = false;
  document.getElementById("route-form")!.inert = false;
  setupRoute(map, {
    setSheet,
    preserveInitialView: initialView !== null,
    // "Vis oplandet herfra" under en valgt adresse (#21): samme opland som fra ø-popup'en
    showOpland: (lon, lat, km, from) => {
      if (!islandsToggle.checked) {
        islandsToggle.checked = true; // oplandet tegnes i ø-laget
        islandsToggle.dispatchEvent(new Event("change"));
      }
      popup.remove();
      opland.show(new maplibregl.LngLat(lon, lat), km, from);
    },
  });

  // Øerne hentes i fliser efter zoom (#4, #8): forenklet oversigt langt ude, fliser for
  // udsnittet tættere på. Indekset giver øernes størrelse (til ruteresultatet) og
  // hvilke fliser der findes.
  ready = true;
  // Også første indlæsning skal have de tematilpassede farver.
  if (theme !== initialTheme) void switchStyle(theme);
  for (const id of ["island-sel", "opland", "opland-casing", "route-free"]) {
    const layer = map.getStyle().layers.find(l => l.id === id)!;
    const themed = themeLayer(layer, initialTheme);
    if (themed.type === "line") map.setPaintProperty(id, "line-color", themed.paint?.["line-color"]);
  }
  const loaded = new Map<string, Promise<GeoJSON.Feature[]>>();
  const existing = new Set<string>();
  const hint = document.querySelector(".hint")!;
  const hintText = hint.textContent;
  const islandsFailed = () => { hint.textContent = "Øerne kunne ikke hentes. Prøv at flytte kortet eller genindlæse siden."; };
  const fetchTile = (key: string) => {
    let p = loaded.get(key);
    if (!p) {
      p = fetch(key === "oversigt" ? "/api/oer/oversigt" : `/api/oer/${key}`)
        .then((r) => (r.ok ? (r.json() as Promise<GeoJSON.FeatureCollection>) : Promise.reject(new Error(String(r.status)))))
        .then((fc) => fc.features);
      p.catch(() => loaded.delete(key)); // prøv igen ved næste flytning
      loaded.set(key, p);
    }
    return p;
  };
  let shown = "";
  let tileSeq = 0;
  let levels: Levels = DEFAULT_LEVELS;
  async function refreshIslands() {
    const z = tileZoomFor(map.getZoom(), levels);
    const b = map.getBounds();
    const keys = z === null ? ["oversigt"]
      : tilesFor({ west: b.getWest(), south: b.getSouth(), east: b.getEast(), north: b.getNorth() }, z, existing);
    const sig = keys.join(",");
    const my = ++tileSeq; // også når udsnittet allerede vises: en ældre hentning må ikke vinde
    if (sig === shown) return;
    try {
      const parts = await Promise.all(keys.map(fetchTile));
      if (my !== tileSeq) return; // kortet er flyttet videre imens
      (map.getSource("islands") as maplibregl.GeoJSONSource).setData({ type: "FeatureCollection", features: parts.flat() });
      shown = sig;
      hint.textContent = hintText;
    } catch {
      if (my === tileSeq) islandsFailed();
    }
  }
  let moveTimer = 0;
  try {
    const r = await fetch("/api/oer/indeks");
    if (!r.ok) throw new Error(String(r.status));
    const idx = (await r.json()) as { km: number[]; niveauer?: Levels; fliser: Record<string, [number, number][]> };
    idx.km.forEach((km, id) => islandKm.set(id, km));
    if (idx.niveauer?.length) levels = idx.niveauer;
    for (const [z, list] of Object.entries(idx.fliser)) for (const [x, y] of list) existing.add(`${z}/${x}/${y}`);
    map.on("moveend", () => {
      clearTimeout(moveTimer);
      moveTimer = window.setTimeout(refreshIslands, 120);
    });
    await refreshIslands();
  } catch {
    islandsFailed();
  }
});

type Stats = {
  region: string; lyskryds: number; veje_km: number; oer: number; oer_over_1km: number;
  stoerste_oe_km: number; stoerste_oe_andel: number; built: string;
};
healthy.then(() => fetch("/api/stats"))
  .then((r) => (r.ok ? (r.json() as Promise<Stats>) : Promise.reject()))
  .then((s) => {
    totals.km = s.veje_km;
    totals.islands = s.oer;
    const share = `${Math.round(s.stoerste_oe_andel * 100)} %`;
    document.getElementById("big-share")!.textContent = share;
    const rows: [string, string][] = [
      ["Lyskryds", nf.format(s.lyskryds)],
      ["Kørbare veje", fmtKm(s.veje_km)],
      ["Lyskryds-fri øer", nf.format(s.oer)],
      ["Heraf over 1 km vej", nf.format(s.oer_over_1km)],
      ["Største ø", `${fmtKm(s.stoerste_oe_km)} (${share})`],
      ["OSM-data fra", new Date(s.built).toLocaleDateString("da-DK", { day: "numeric", month: "short", year: "numeric" })],
    ];
    document.getElementById("stats-list")!.replaceChildren(
      ...rows.flatMap(([k, v]) => {
        const dt = document.createElement("dt");
        dt.textContent = k;
        const dd = document.createElement("dd");
        dd.textContent = v;
        return [dt, dd];
      }),
    );
  })
  .catch(() => {
    document.getElementById("stats-list")!.textContent = "Tallene kunne ikke hentes lige nu.";
  });
