import * as maplibregl from "maplibre-gl";
import workerUrl from "maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url";
maplibregl.setWorkerUrl(workerUrl);
import "maplibre-gl/dist/maplibre-gl.css";
import "./style.css";
import { setupRoute } from "./route";

// Otte tydelige farver; nabo-øer har forskelligt indeks (pipeline/greedy_colors)
const PALETTE = ["#2b59c3", "#1f9d55", "#d9480f", "#7048e8", "#0c8599", "#c2255c", "#a07a00", "#5c940d"];

const map = new maplibregl.Map({
  container: "map",
  style: "https://tiles.openfreemap.org/styles/positron",
  center: [10.35, 55.3],
  zoom: 8.6,
  hash: true,
  attributionControl: { compact: true },
});
if (window.matchMedia("(min-width: 721px)").matches) map.setPadding({ left: 380, top: 0, right: 0, bottom: 0 });
else map.setPadding({ left: 0, top: 0, right: 0, bottom: window.innerHeight * 0.4 });
map.addControl(new maplibregl.NavigationControl({ showCompass: false }), "top-right");

const fmt = new Intl.NumberFormat("da-DK");

map.on("load", () => {
  map.addSource("islands", { type: "geojson", data: "/data/islands.geojson" });
  map.addSource("signals", { type: "geojson", data: "/data/signals.geojson" });

  map.addLayer({
    id: "islands",
    type: "line",
    source: "islands",
    layout: { "line-cap": "round", "line-join": "round" },
    paint: {
      "line-color": ["match", ["get", "c"], ...PALETTE.flatMap((col, i) => [i, col]), "#9aa0aa"] as any,
      "line-width": ["interpolate", ["linear"], ["zoom"], 7, 0.8, 11, 2, 15, 5],
      "line-opacity": 0.9,
    },
  });
  map.addLayer({
    id: "signals",
    type: "circle",
    source: "signals",
    paint: {
      "circle-color": "#e5484d",
      "circle-stroke-color": "#fff",
      "circle-stroke-width": ["interpolate", ["linear"], ["zoom"], 8, 0.5, 14, 1.5],
      "circle-radius": ["interpolate", ["linear"], ["zoom"], 7, 1.8, 12, 4, 16, 8],
    },
  });

  const popup = new maplibregl.Popup({ closeButton: false, closeOnClick: true });
  map.on("click", "islands", (e) => {
    const p = e.features?.[0]?.properties as { id: number; km: number } | undefined;
    if (!p) return;
    const text =
      p.id < 0
        ? "Stump mellem to lyskryds"
        : `Ø nr. ${fmt.format(p.id + 1)} af ${fmt.format(islandCount)}: ${fmt.format(p.km)} km vej uden lyskryds`;
    popup.setLngLat(e.lngLat).setText(text).addTo(map);
  });
  map.on("click", "signals", (e) => {
    const n = (e.features?.[0]?.properties as { n: number } | undefined)?.n ?? 1;
    popup.setLngLat(e.lngLat).setText(`Lyskryds (${n} signal${n === 1 ? "" : "er"} i OSM)`).addTo(map);
  });
  for (const layer of ["islands", "signals"]) {
    map.on("mouseenter", layer, () => (map.getCanvas().style.cursor = "pointer"));
    map.on("mouseleave", layer, () => (map.getCanvas().style.cursor = ""));
  }
  setupRoute(map);
});

let islandCount = 0;
type Stats = {
  region: string; lyskryds: number; veje_km: number; oer: number; oer_over_1km: number;
  stoerste_oe_km: number; stoerste_oe_andel: number; built: string;
};
fetch("/api/stats")
  .then((r) => r.json() as Promise<Stats>)
  .then((s) => {
    islandCount = s.oer;
    const rows: [string, string][] = [
      ["Region", s.region === "fyn" ? "Fyn og øerne" : s.region],
      ["Lyskryds", fmt.format(s.lyskryds)],
      ["Kørbare veje", `${fmt.format(Math.round(s.veje_km))} km`],
      ["Lyskryds-fri øer", fmt.format(s.oer)],
      ["… heraf over 1 km", fmt.format(s.oer_over_1km)],
      ["Største ø", `${fmt.format(Math.round(s.stoerste_oe_km))} km (${Math.round(s.stoerste_oe_andel * 100)} %)`],
      ["OSM-data fra", new Date(s.built).toLocaleDateString("da-DK")],
    ];
    const dl = document.getElementById("stats-list")!;
    dl.replaceChildren(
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
    document.getElementById("stats-list")!.textContent = "Kunne ikke hente tal.";
  });
