// Opland uden lyskryds (#18): de veje, man kan nå fra et punkt uden at køre gennem et
// lyskryds, inden for 5-30 minutter eller på hele øen. Startes fra ø-popup'en eller fra
// "Vis oplandet herfra" under en valgt adresse (#21).
import * as maplibregl from "maplibre-gl";
import { type OplandProps, OPLAND_HELE_OE_MAX_KM, oplandText } from "./island";
import { isMobile, mapPadding, reducedMotion } from "./util";

const EMPTY: GeoJSON.FeatureCollection = { type: "FeatureCollection", features: [] };

export function setupOpland(map: maplibregl.Map, opts: { setSheet: (open: boolean) => void }) {
  const bar = document.getElementById("opland-bar")!;
  const text = document.getElementById("opland-text")!;
  const choices = [...bar.querySelectorAll<HTMLButtonElement>("button[data-min]")];
  const close = document.getElementById("opland-close") as HTMLButtonElement;
  const marker = new maplibregl.Marker({ color: "#14171c", scale: 0.8 });

  map.addSource("opland", { type: "geojson", data: EMPTY });
  // Under ruten og lyskrydsene, over øerne
  map.addLayer({
    id: "opland-casing", type: "line", source: "opland",
    layout: { "line-cap": "round", "line-join": "round" },
    paint: { "line-color": "#ffffff", "line-width": ["interpolate", ["linear"], ["zoom"], 8, 3, 12, 6, 16, 12] },
  }, "signals");
  map.addLayer({
    id: "opland", type: "line", source: "opland",
    layout: { "line-cap": "round", "line-join": "round" },
    paint: { "line-color": "#14171c", "line-width": ["interpolate", ["linear"], ["zoom"], 8, 1.6, 12, 3.5, 16, 7] },
  }, "signals");

  let at: [number, number] | null = null;
  let returnFocus: HTMLElement | null = null; // knappen, der åbnede bjælken, hvis den findes
  let seq = 0;

  function select(min: number | null) {
    for (const b of choices) b.setAttribute("aria-pressed", String((b.dataset.min || null) === (min === null ? null : String(min))));
  }

  async function load(min: number | null, fit: boolean) {
    if (!at) return;
    const my = ++seq;
    select(min);
    text.textContent = "Henter …";
    const q = `/api/opland?p=${at[0].toFixed(5)},${at[1].toFixed(5)}${min === null ? "" : `&min=${min}`}`;
    try {
      const r = await fetch(q);
      if (my !== seq) return;
      if (!r.ok) {
        const d = (await r.json().catch(() => null)) as { detail?: string } | null;
        if (my !== seq) return;
        text.textContent = d?.detail ?? "Oplandet kunne ikke hentes. Prøv igen.";
        (map.getSource("opland") as maplibregl.GeoJSONSource).setData(EMPTY);
        return;
      }
      const f = (await r.json()) as GeoJSON.Feature<GeoJSON.MultiLineString, OplandProps>;
      if (my !== seq) return;
      (map.getSource("opland") as maplibregl.GeoJSONSource).setData(f);
      text.textContent = oplandText(f.properties);
      const pts = f.geometry.coordinates.flat();
      if (fit && pts.length) {
        const b = new maplibregl.LngLatBounds(pts[0] as [number, number], pts[0] as [number, number]);
        for (const p of pts) b.extend(p as [number, number]);
        // bjælken ligger over kortet nederst; hold linjerne fri af den
        const pad = mapPadding();
        pad.bottom = Math.max(pad.bottom, window.innerHeight - bar.getBoundingClientRect().top + 16);
        map.fitBounds(b, { padding: pad, maxZoom: 15, animate: !reducedMotion() });
      }
    } catch {
      if (my === seq) text.textContent = "Oplandet kunne ikke hentes. Tjek forbindelsen og prøv igen.";
    }
  }

  function hide() {
    if (bar.hidden) return;
    const hadFocus = bar.contains(document.activeElement);
    at = null;
    seq++;
    bar.hidden = true;
    marker.remove();
    (map.getSource("opland") as maplibregl.GeoJSONSource).setData(EMPTY);
    if (!hadFocus) return;
    // tilbage til knappen, der åbnede bjælken; popup-knappen findes ikke mere, så ellers kortet
    if (returnFocus?.isConnected && returnFocus.offsetParent !== null) returnFocus.focus();
    else map.getCanvas().focus();
    returnFocus = null;
  }

  // På mobil ligger bjælken lige over bundarket, også når det klappes ud eller ind
  const panel = document.getElementById("panel")!;
  function placeBar() {
    bar.style.bottom = isMobile() && !bar.hidden ? `${panel.getBoundingClientRect().height + 8}px` : "";
  }
  new ResizeObserver(placeBar).observe(panel);
  window.addEventListener("resize", placeBar);

  for (const b of choices) b.addEventListener("click", () => load(b.dataset.min ? Number(b.dataset.min) : null, true));
  close.addEventListener("click", hide);
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && !bar.hidden && !(e.target instanceof HTMLInputElement)) hide(); });
  map.getContainer().addEventListener("lyskryds:picking", hide);

  /** Vis oplandet fra et punkt. islandKm: øens størrelse, så "Hele øen" kun tilbydes for små øer. */
  function show(lngLat: maplibregl.LngLat, islandKm: number, from: HTMLElement | null = null) {
    at = [lngLat.lng, lngLat.lat];
    returnFocus = from;
    marker.setLngLat(lngLat).addTo(map);
    const whole = choices.find((b) => !b.dataset.min)!;
    whole.hidden = islandKm > OPLAND_HELE_OE_MAX_KM;
    if (isMobile()) opts.setSheet(false); // giv kortet plads; bjælken følger bundarket (nedenfor)
    bar.hidden = false;
    placeBar();
    const first = whole.hidden ? 10 : null;
    load(first, true);
    choices.find((b) => (b.dataset.min || null) === (first === null ? null : String(first)))?.focus();
  }

  return { show, hide };
}
