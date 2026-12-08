import * as maplibregl from "maplibre-gl";

type Addr = { tekst: string; lon: number; lat: number };
type Route = {
  tid_s: number;
  distance_m: number;
  lyskryds: number;
  lyskryds_punkter: [number, number][];
  geometri: GeoJSON.LineString;
};
type RouteResponse = { uden_lyskryds: Route; normal: Route };

const chosen: Record<"fra" | "til", Addr | null> = { fra: null, til: null };
const COLOR_FREE = "#16181d";
const COLOR_NORMAL = "#e5484d";

function fmtTime(s: number): string {
  const m = Math.round(s / 60);
  return m < 60 ? `${m} min` : `${Math.floor(m / 60)} t ${m % 60} min`;
}
function fmtKm(m: number): string {
  return `${(m / 1000).toLocaleString("da-DK", { maximumFractionDigits: 1 })} km`;
}

function setupAutocomplete(input: HTMLInputElement, key: "fra" | "til", onPick: () => void) {
  const list = input.nextElementSibling as HTMLUListElement;
  let items: Addr[] = [];
  let active = -1;
  let timer: number | undefined;
  let seq = 0;

  const render = () => {
    list.replaceChildren(
      ...items.map((a, i) => {
        const li = document.createElement("li");
        li.role = "option";
        li.textContent = a.tekst;
        li.setAttribute("aria-selected", String(i === active));
        li.addEventListener("mousedown", (e) => {
          e.preventDefault();
          pick(i);
        });
        return li;
      }),
    );
    list.hidden = items.length === 0;
  };
  const pick = (i: number) => {
    const a = items[i];
    if (!a) return;
    chosen[key] = a;
    input.value = a.tekst;
    items = [];
    render();
    onPick();
  };

  input.addEventListener("input", () => {
    chosen[key] = null;
    window.clearTimeout(timer);
    const q = input.value.trim();
    if (q.length < 2) {
      items = [];
      render();
      return;
    }
    timer = window.setTimeout(async () => {
      const my = ++seq;
      const r = await fetch(`/api/adresser?q=${encodeURIComponent(q)}`);
      if (!r.ok || my !== seq) return;
      items = await r.json();
      active = items.length ? 0 : -1;
      render();
    }, 150);
  });
  input.addEventListener("keydown", (e) => {
    if (list.hidden) return;
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      active = (active + (e.key === "ArrowDown" ? 1 : -1) + items.length) % items.length;
      render();
    } else if (e.key === "Enter" && active >= 0) {
      e.preventDefault();
      pick(active);
    } else if (e.key === "Escape") {
      items = [];
      render();
    }
  });
  input.addEventListener("blur", () => window.setTimeout(() => ((items = []), render()), 100));
}

export function setupRoute(map: maplibregl.Map): void {
  const form = document.getElementById("route-form") as HTMLFormElement;
  const fra = document.getElementById("fra") as HTMLInputElement;
  const til = document.getElementById("til") as HTMLInputElement;
  const go = document.getElementById("go") as HTMLButtonElement;
  const result = document.getElementById("result")!;

  const empty: GeoJSON.FeatureCollection = { type: "FeatureCollection", features: [] };
  map.addSource("route", { type: "geojson", data: empty });
  map.addSource("route-signals", { type: "geojson", data: empty });
  map.addLayer({
    id: "route-normal", type: "line", source: "route", filter: ["==", ["get", "k"], "normal"],
    layout: { "line-cap": "round", "line-join": "round" },
    paint: { "line-color": COLOR_NORMAL, "line-width": 4, "line-opacity": 0.75, "line-dasharray": [1.5, 1.5] },
  });
  map.addLayer({
    id: "route-casing", type: "line", source: "route", filter: ["==", ["get", "k"], "uden"],
    layout: { "line-cap": "round", "line-join": "round" },
    paint: { "line-color": "#fff", "line-width": 9 },
  });
  map.addLayer({
    id: "route-free", type: "line", source: "route", filter: ["==", ["get", "k"], "uden"],
    layout: { "line-cap": "round", "line-join": "round" },
    paint: { "line-color": COLOR_FREE, "line-width": 5 },
  });
  map.addLayer({
    id: "route-signals", type: "circle", source: "route-signals",
    paint: { "circle-color": "#e5484d", "circle-radius": 7, "circle-stroke-color": "#16181d", "circle-stroke-width": 2 },
  });
  const markers = [new maplibregl.Marker({ color: "#16181d" }), new maplibregl.Marker({ color: "#2b59c3" })];

  const calc = async () => {
    const a = chosen.fra, b = chosen.til;
    if (!a || !b) {
      result.innerHTML = `<p class="error">Vælg begge adresser fra listen.</p>`;
      return;
    }
    go.disabled = true;
    go.textContent = "Beregner…";
    result.replaceChildren();
    try {
      const r = await fetch(`/api/rute?fra=${a.lon},${a.lat}&til=${b.lon},${b.lat}`);
      if (!r.ok) {
        const err = await r.json().catch(() => ({ detail: "Ukendt fejl" }));
        throw new Error(typeof err.detail === "string" ? err.detail : "Ruten kunne ikke beregnes");
      }
      const d: RouteResponse = await r.json();
      show(d, a, b);
    } catch (e) {
      const p = document.createElement("p");
      p.className = "error";
      p.textContent = (e as Error).message;
      result.replaceChildren(p);
    } finally {
      go.disabled = false;
      go.textContent = "Find rute";
    }
  };

  const show = (d: RouteResponse, a: Addr, b: Addr) => {
    const u = d.uden_lyskryds, n = d.normal;
    (map.getSource("route") as maplibregl.GeoJSONSource).setData({
      type: "FeatureCollection",
      features: [
        { type: "Feature", properties: { k: "normal" }, geometry: n.geometri },
        { type: "Feature", properties: { k: "uden" }, geometry: u.geometri },
      ],
    });
    (map.getSource("route-signals") as maplibregl.GeoJSONSource).setData({
      type: "FeatureCollection",
      features: u.lyskryds_punkter.map((c) => ({ type: "Feature", properties: {}, geometry: { type: "Point", coordinates: c } })),
    });
    markers[0].setLngLat([a.lon, a.lat]).addTo(map);
    markers[1].setLngLat([b.lon, b.lat]).addTo(map);
    const bounds = new maplibregl.LngLatBounds();
    for (const c of [...u.geometri.coordinates, ...n.geometri.coordinates]) bounds.extend(c as [number, number]);
    map.fitBounds(bounds, { padding: 60, maxZoom: 15 });

    const verdict = document.createElement("p");
    if (u.lyskryds === 0) {
      verdict.className = "verdict zero";
      verdict.textContent = "Det kan lade sig gøre: 0 lyskryds!";
    } else {
      verdict.className = "verdict some";
      verdict.textContent = `Umuligt uden mindst ${u.lyskryds} lyskryds.`;
    }
    const extra = u.tid_s - n.tid_s;
    const dl = document.createElement("dl");
    dl.className = "compare";
    const row = (label: string, color: string, r: Route) => {
      const dt = document.createElement("dt");
      const sw = document.createElement("span");
      sw.className = "swatch";
      sw.style.background = color;
      dt.append(sw, label);
      const dd = document.createElement("dd");
      dd.textContent = `${fmtTime(r.tid_s)}, ${fmtKm(r.distance_m)}, ${r.lyskryds} lyskryds`;
      dl.append(dt, dd);
    };
    row(u.lyskryds === 0 ? "Uden lyskryds" : "Færrest lyskryds", COLOR_FREE, u);
    row("Hurtigste rute", COLOR_NORMAL, n);
    const note = document.createElement("p");
    note.className = "lead";
    note.style.marginTop = "8px";
    note.textContent =
      n.lyskryds <= u.lyskryds
        ? "Den hurtigste rute er allerede den med færrest lyskryds."
        : `Du slipper for ${n.lyskryds - u.lyskryds} lyskryds${extra > 30 ? ` for ${fmtTime(extra)} ekstra køretid` : " uden at det koster tid"}.`;
    result.replaceChildren(verdict, dl, note);
    result.scrollIntoView({ block: "nearest", behavior: "smooth" });
  };

  setupAutocomplete(fra, "fra", () => til.focus());
  setupAutocomplete(til, "til", () => void calc());
  form.addEventListener("submit", (e) => {
    e.preventDefault();
    void calc();
  });
}
