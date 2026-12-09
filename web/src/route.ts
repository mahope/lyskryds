import * as maplibregl from "maplibre-gl";
import { esc, fmtDist, fmtKm, fmtTime, islandKm, isMobile, mapPadding, nf, plural, reducedMotion } from "./util";
import { shareRoute } from "./share";
import { gpxFilename, routeGpx } from "./gpx";
import { type IslandInfo, islandText } from "./island";
import { directionsHtml, type Step } from "./directions";
import { compareText } from "./compare";
import { type Addr, currentPosition, roadPoint } from "./position";
import { routeAnnouncement } from "./route-announcement";
import { routeRequest, RouteError } from "./network";

type Key = "fra" | "til";
type Route = {
  tid_s: number;
  distance_m: number;
  lyskryds: number;
  lyskryds_kryds?: [number, number][];
  lyskryds_punkter: [number, number][];
  oe?: [number, number] | null;
  geometri: GeoJSON.LineString;
  vejvisning?: Step[];
};
type RouteResponse = { uden_lyskryds: Route; normal: Route };

const GO = "#0a7a45";
const GO_DARK = "#05371f";
const FAST = "#4b5563";
const SIGNAL = "#d42a2f";

// ---------------------------------------------------------------- autocomplete

class AddressField {
  readonly input: HTMLInputElement;
  private dropdown: HTMLElement;
  private list: HTMLUListElement;
  private status: HTMLElement;
  private msg: HTMLElement;
  private items: Addr[] = [];
  private active = -1;
  private timer?: number;
  private spinTimer?: number;
  private ctrl?: AbortController;
  private info: HTMLElement;
  private infoCtrl?: AbortController;
  revision = 0;
  chosen: Addr | null = null;
  onPick: () => void = () => {};

  constructor(readonly key: Key) {
    this.input = document.getElementById(key) as HTMLInputElement;
    const combo = this.input.parentElement!;
    this.dropdown = combo.querySelector(".dropdown")!;
    this.list = combo.querySelector("ul")!;
    this.status = combo.querySelector(".dropdown-status")!;
    this.msg = document.getElementById(`${key}-msg`)!;
    this.info = document.getElementById(`${key}-info`)!;

    this.input.addEventListener("input", () => this.onInput());
    this.input.addEventListener("keydown", (e) => this.onKey(e));
    this.input.addEventListener("focus", () => {
      if (!this.chosen && this.items.length) this.open();
    });
    this.input.addEventListener("blur", () => window.setTimeout(() => this.close(), 120));
  }

  /** Sat af setupRoute: viser oplandet uden lyskryds fra adressen (#21). */
  onOpland: ((a: Addr, km: number, from: HTMLElement) => void) | null = null;

  set(a: Addr | null) {
    this.revision++;
    window.clearTimeout(this.timer);
    window.clearTimeout(this.spinTimer);
    this.ctrl?.abort();
    this.chosen = a;
    this.input.value = a?.tekst ?? "";
    this.input.parentElement!.parentElement!.classList.toggle("is-set", !!a);
    this.setError("");
    this.items = [];
    this.close();
    void this.showIsland(a);
  }

  /** Vis hvilken lyskryds-fri ø adressen ligger på, og vejen til den store ø (#17). */
  private async showIsland(a: Addr | null) {
    this.infoCtrl?.abort();
    this.info.textContent = "";
    if (!a) return;
    const ctrl = (this.infoCtrl = new AbortController());
    try {
      const r = await fetch(`/api/oe?p=${a.lon},${a.lat}`, { signal: ctrl.signal });
      if (!r.ok) return;
      const info = (await r.json()) as IslandInfo;
      this.info.textContent = islandText(info);
      // Oplandet kan ellers kun åbnes ved et klik på kortet (#21); knappen gør det muligt
      // med tastatur og skærmlæser for en valgt adresse
      // ikke for stumper mellem to lyskryds (oe -1), som kortets popup heller ikke tilbyder
      if (this.onOpland && info.oe !== null && info.oe >= 0) {
        const b = document.createElement("button");
        b.type = "button";
        b.className = "info-action";
        b.textContent = "Vis oplandet herfra";
        // navnet begynder med den synlige tekst (WCAG 2.5.3, talestyring)
        b.setAttribute("aria-label", `Vis oplandet herfra: ${a.tekst}`);
        b.addEventListener("click", () => this.onOpland?.(a, info.km ?? 0, b));
        this.info.append(" ", b);
      }
    } catch {
      /* ø-info er en bonus; fejl skjules */
    }
  }

  setError(text: string) {
    this.msg.textContent = text;
    if (text) this.input.setAttribute("aria-invalid", "true");
    else this.input.removeAttribute("aria-invalid");
  }

  /** Brug valgt adresse, ellers det bedste forslag til det indtastede. */
  async resolve(): Promise<Addr | null> {
    if (this.chosen) return this.chosen;
    const q = this.input.value.trim();
    if (q.length < 2) {
      this.setError(q ? "Skriv lidt mere af adressen." : `Skriv en adresse i ${this.key === "fra" ? "Fra" : "Til"}.`);
      return null;
    }
    try {
      const res = await this.search(q, 1);
      if (res[0]) {
        this.set(res[0]);
        return res[0];
      }
      this.setError(`Vi kan ikke finde "${q}". Prøv med vejnavn, husnummer og postnummer.`);
    } catch {
      this.setError("Adressesøgningen svarer ikke. Prøv igen om lidt.");
    }
    return null;
  }

  private async search(q: string, limit = 8, signal?: AbortSignal): Promise<Addr[]> {
    const r = await fetch(`/api/adresser?q=${encodeURIComponent(q)}&limit=${limit}`, { signal });
    if (!r.ok) throw new Error(String(r.status));
    return r.json();
  }

  private onInput() {
    this.revision++;
    this.chosen = null;
    void this.showIsland(null);
    this.input.parentElement!.parentElement!.classList.remove("is-set");
    this.setError("");
    window.clearTimeout(this.timer);
    window.clearTimeout(this.spinTimer);
    this.ctrl?.abort();
    const q = this.input.value.trim();
    if (q.length < 2) {
      this.items = [];
      this.close();
      return;
    }
    this.timer = window.setTimeout(() => void this.fetchItems(q), 140);
  }

  private async fetchItems(q: string) {
    const ctrl = (this.ctrl = new AbortController());
    // Vis "Søger…" først, når svaret tøver, så listen ikke blinker.
    this.spinTimer = window.setTimeout(() => {
      this.items = [];
      this.render(`<span class="spinner"></span>Søger efter adresser…`);
    }, 220);
    try {
      const res = await this.search(q, 8, ctrl.signal);
      window.clearTimeout(this.spinTimer);
      this.items = res;
      this.active = res.length ? 0 : -1;
      this.render(res.length ? "" : `Ingen adresser matcher "${esc(q)}". Tjek stavningen, eller skriv postnummeret med.`, q);
    } catch (e) {
      window.clearTimeout(this.spinTimer);
      if ((e as Error).name === "AbortError") return;
      this.items = [];
      this.render("Adressesøgningen svarer ikke. Prøv igen om lidt.");
    }
  }

  private render(status = "", q = "") {
    const words = q.toLowerCase().split(/[\s,]+/).filter((w) => w.length > 1);
    this.list.replaceChildren(
      ...this.items.map((a, i) => {
        const li = document.createElement("li");
        li.id = `${this.key}-opt-${i}`;
        li.setAttribute("role", "option");
        li.setAttribute("aria-selected", String(i === this.active));
        const cut = a.tekst.indexOf(", ");
        const main = cut > 0 ? a.tekst.slice(0, cut) : a.tekst;
        const sub = cut > 0 ? a.tekst.slice(cut + 2) : "";
        li.innerHTML = `<span class="s-main">${highlight(main, words)}</span>${sub ? `<span class="s-sub">${esc(sub)}</span>` : ""}`;
        li.addEventListener("mousedown", (e) => {
          e.preventDefault();
          this.pick(i);
        });
        return li;
      }),
    );
    this.status.innerHTML = status;
    if (this.items.length || status) this.open();
    else this.close();
    this.syncActive();
  }

  private syncActive() {
    const opts = this.list.querySelectorAll("li");
    opts.forEach((li, i) => li.setAttribute("aria-selected", String(i === this.active)));
    if (this.active >= 0 && opts[this.active]) {
      this.input.setAttribute("aria-activedescendant", opts[this.active].id);
      opts[this.active].scrollIntoView({ block: "nearest" });
    } else this.input.removeAttribute("aria-activedescendant");
  }

  private open() {
    this.dropdown.hidden = false;
    this.input.setAttribute("aria-expanded", "true");
  }

  private close() {
    this.dropdown.hidden = true;
    this.input.setAttribute("aria-expanded", "false");
    this.input.removeAttribute("aria-activedescendant");
  }

  private pick(i: number) {
    const a = this.items[i];
    if (!a) return;
    this.set(a);
    this.onPick();
  }

  private onKey(e: KeyboardEvent) {
    const isOpen = !this.dropdown.hidden && this.items.length > 0;
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      if (!this.items.length) return;
      e.preventDefault();
      if (!isOpen) this.open();
      const n = this.items.length;
      this.active = (this.active + (e.key === "ArrowDown" ? 1 : -1) + n) % n;
      this.syncActive();
    } else if (e.key === "Enter" && isOpen && this.active >= 0) {
      e.preventDefault();
      this.pick(this.active);
    } else if (e.key === "Escape") {
      if (!this.dropdown.hidden) {
        e.preventDefault();
        this.close();
      }
    }
  }
}

function highlight(text: string, words: string[]): string {
  if (!words.length) return esc(text);
  const re = new RegExp(`(${words.map((w) => w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("|")})`, "gi");
  return text
    .split(re)
    .map((part, i) => (i % 2 ? `<mark>${esc(part)}</mark>` : esc(part)))
    .join("");
}

// ---------------------------------------------------------------- kort og resultat

function markerEl(key: Key): HTMLElement {
  const el = document.createElement("div");
  el.className = `marker marker-${key}`;
  const tag = document.createElement("span");
  tag.textContent = key === "fra" ? "Fra" : "Til";
  el.append(tag);
  return el;
}

export function setupRoute(
  map: maplibregl.Map,
  opts: {
    setSheet: (open: boolean) => void;
    preserveInitialView: boolean;
    showOpland?: (lon: number, lat: number, km: number, from: HTMLElement) => void;
  },
): void {
  const form = document.getElementById("route-form") as HTMLFormElement;
  const go = document.getElementById("go") as HTMLButtonElement;
  const result = document.getElementById("result")!;
  const routeStatus = document.getElementById("route-status")!;
  // "Undgå motorvej" (#19): ruterne beregnes uden motorveje og -ramper
  const avoidMw = document.getElementById("avoid-motorway") as HTMLInputElement;
  const fields = { fra: new AddressField("fra"), til: new AddressField("til") };
  if (opts.showOpland) {
    const show = opts.showOpland;
    for (const f of [fields.fra, fields.til]) f.onOpland = (a, km, from) => show(a.lon, a.lat, km, from);
  }

  const empty: GeoJSON.FeatureCollection = { type: "FeatureCollection", features: [] };
  map.addSource("route", { type: "geojson", data: empty });
  map.addSource("route-signals", { type: "geojson", data: empty });
  const round = { "line-cap": "round", "line-join": "round" } as const;
  const kIs = (k: string) => ["==", ["get", "k"], k] as any;
  // Hurtigste rute nederst: grå og stiplet
  map.addLayer({ id: "route-fast-casing", type: "line", source: "route", filter: kIs("normal"), layout: round,
    paint: { "line-color": "#ffffff", "line-width": ["interpolate", ["linear"], ["zoom"], 8, 6, 14, 10] } });
  map.addLayer({ id: "route-fast", type: "line", source: "route", filter: kIs("normal"), layout: round,
    paint: { "line-color": FAST, "line-width": ["interpolate", ["linear"], ["zoom"], 8, 3, 14, 5], "line-dasharray": [1.4, 1.6] } });
  // Lyskryds på den hurtigste rute: røde ringe, under den grønne rute
  map.addLayer({ id: "route-signals-fast", type: "circle", source: "route-signals", filter: kIs("normal"),
    paint: {
      "circle-color": "#ffffff",
      "circle-radius": ["interpolate", ["linear"], ["zoom"], 8, 5.5, 14, 8],
      "circle-stroke-color": SIGNAL,
      "circle-stroke-width": 3,
    } });
  // Ruten uden lyskryds øverst: kraftig grøn med mørk kant og hvid luft
  map.addLayer({ id: "route-free-casing", type: "line", source: "route", filter: kIs("uden"), layout: round,
    paint: { "line-color": GO_DARK, "line-width": ["interpolate", ["linear"], ["zoom"], 8, 9, 14, 15] } });
  map.addLayer({ id: "route-free-halo", type: "line", source: "route", filter: kIs("uden"), layout: round,
    paint: { "line-color": "#ffffff", "line-width": ["interpolate", ["linear"], ["zoom"], 8, 7, 14, 12] } });
  map.addLayer({ id: "route-free", type: "line", source: "route", filter: kIs("uden"), layout: round,
    paint: { "line-color": GO, "line-width": ["interpolate", ["linear"], ["zoom"], 8, 5, 14, 8.5] } });
  // Lyskryds på den grønne rute (kun når de ikke kan undgås): fyldte røde prikker øverst
  map.addLayer({ id: "route-signals", type: "circle", source: "route-signals", filter: kIs("uden"),
    paint: {
      "circle-color": SIGNAL,
      "circle-radius": ["interpolate", ["linear"], ["zoom"], 8, 5, 14, 8],
      "circle-stroke-color": "#ffffff",
      "circle-stroke-width": 2.5,
    } });

  const markers: Record<Key, maplibregl.Marker> = {
    fra: new maplibregl.Marker({ element: markerEl("fra") }),
    til: new maplibregl.Marker({ element: markerEl("til") }),
  };
  // ---- Vælg Fra/Til ved at klikke på kortet (nålen i feltet). Fra efterfølges af Til.
  const hint = document.getElementById("pick-hint")!;
  const hintText = document.getElementById("pick-hint-text")!;
  const cancelBtn = document.getElementById("pick-cancel") as HTMLButtonElement;
  const pickBtns = [...document.querySelectorAll<HTMLButtonElement>("button.pick")];
  const touch = window.matchMedia("(pointer: coarse)").matches;
  let picking: Key | null = null;
  let pickSeq = 0; // øges ved hvert skift, så et forsinket svar fra et gammelt valg kasseres
  let sheetWasOpen = true;
  const label = (k: Key) => (k === "fra" ? "Fra" : "Til");
  const setPicking = (k: Key | null) => {
    const was = picking;
    picking = k;
    pickSeq++;
    if (k === "fra") fields.fra.revision++;
    document.body.classList.toggle("is-picking", !!k);
    map.getCanvas().style.cursor = k ? "crosshair" : "";
    for (const b of pickBtns) b.setAttribute("aria-pressed", String(b.dataset.pick === k));
    // Statusregionen bliver i DOM'en; kun klassen skifter, så skærmlæsere hører teksten
    hint.classList.toggle("is-on", !!k);
    cancelBtn.hidden = !k;
    hintText.textContent = k
      ? `${touch ? "Tryk" : "Klik"} på kortet for at vælge ${label(k)}.${touch ? "" : " Esc annullerer."}`
      : "";
    if (k) {
      map.doubleClickZoom.disable(); // ellers kan et dobbeltklik sætte både Fra og Til
      map.getContainer().dispatchEvent(new Event("lyskryds:picking")); // lukker åbne ø-popups (main.ts)
    } else window.setTimeout(() => map.doubleClickZoom.enable(), 350);
    // På mobil dækker bundarket kortet, mens man vælger; bagefter genskabes det, som det var
    if (isMobile()) {
      if (k && !was) sheetWasOpen = !document.getElementById("panel-body")!.hidden;
      if (k) opts.setSheet(false);
      else if (was) opts.setSheet(sheetWasOpen);
    }
  };
  for (const b of pickBtns)
    b.addEventListener("click", () => setPicking(picking === b.dataset.pick ? null : (b.dataset.pick as Key)));
  cancelBtn.addEventListener("click", () => setPicking(null));
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && picking && !document.querySelector("dialog[open]")) setPicking(null);
  });
  // En markør sat fra kortet hører til feltets værdi; skrives der i feltet, fjernes den
  for (const k of ["fra", "til"] as const)
    fields[k].input.addEventListener("input", () => {
      if (!last) markers[k].remove();
    });
  map.on("click", async (e) => {
    const k = picking;
    if (!k) return;
    const seq = ++pickSeq;
    hintText.textContent = "Finder nærmeste vej…";
    try {
      const pt = await roadPoint(e.lngLat.lng, e.lngLat.lat);
      if (seq !== pickSeq) return; // valget er skiftet eller annulleret imens
      if (!pt) {
        hintText.textContent = "Der er ingen vej i nærheden. Vælg et punkt tættere på en vej.";
        return;
      }
      fields[k].set({ tekst: pt.tekst, lon: pt.lon, lat: pt.lat });
      markers[k].setLngLat([pt.lon, pt.lat]).addTo(map);
      const other: Key = k === "fra" ? "til" : "fra";
      if (k === "fra" && !fields.til.chosen) setPicking("til");
      else {
        setPicking(null);
        if (fields[other].chosen) void calc();
      }
    } catch {
      if (seq === pickSeq) hintText.textContent = "Punktet kunne ikke slås op. Prøv igen.";
    }
  });

  const layersFor = { uden: ["route-free-casing", "route-free-halo", "route-free"], normal: ["route-fast-casing", "route-fast"] };
  let last: { d: RouteResponse; a: Addr; b: Addr } | null = null;
  const visible = { uden: true, normal: true };

  const setVisible = (k: "uden" | "normal", on: boolean) => {
    visible[k] = on;
    for (const l of layersFor[k]) map.setLayoutProperty(l, "visibility", on ? "visible" : "none");
    if (last) drawSignals(last.d);
  };

  const drawSignals = (d: RouteResponse) => {
    const pts: GeoJSON.Feature[] = [];
    const add = (r: Route, k: string) =>
      (r.lyskryds_kryds ?? r.lyskryds_punkter).forEach((c) =>
        pts.push({ type: "Feature", properties: { k }, geometry: { type: "Point", coordinates: c } }));
    if (visible.normal && !sameRoute(d)) add(d.normal, "normal");
    if (visible.uden) add(d.uden_lyskryds, "uden");
    (map.getSource("route-signals") as maplibregl.GeoJSONSource).setData({ type: "FeatureCollection", features: pts });
  };

  const sameRoute = (d: RouteResponse) => d.normal.lyskryds <= d.uden_lyskryds.lyskryds;

  const dimIslands = (oe: number[] | null) => {
    if (!map.getLayer("islands")) return;
    map.setPaintProperty("islands", "line-opacity",
      oe ? ["case", ["in", ["get", "id"], ["literal", oe]], 0.4, 0.14] : 0.9);
    map.setPaintProperty("signals", "circle-opacity", oe ? 0.35 : 1);
    map.setPaintProperty("signals", "circle-stroke-opacity", oe ? 0.35 : 1);
    map.setFilter("island-sel", ["==", ["get", "id"], -999]);
  };

  const clear = () => {
    last = null;
    (map.getSource("route") as maplibregl.GeoJSONSource).setData(empty);
    (map.getSource("route-signals") as maplibregl.GeoJSONSource).setData(empty);
    markers.fra.remove();
    markers.til.remove();
    dimIslands(null);
    document.body.classList.remove("has-route");
    result.replaceChildren();
    routeStatus.textContent = "";
    const url = new URL(location.href);
    url.search = "";
    history.replaceState(null, "", url);
  };

  let busy = false;
  let again = false; // en ny beregning blev bedt om, mens den forrige kørte
  const calc = async (preserveView = false): Promise<void> => {
    if (busy) {
      again = true;
      return;
    }
    const [a, b] = await Promise.all([fields.fra.resolve(), fields.til.resolve()]);
    if (!a || !b) {
      (!a ? fields.fra : fields.til).input.focus();
      return;
    }
    if (a.lon === b.lon && a.lat === b.lat) {
      fields.til.setError("Fra og Til er den samme adresse.");
      fields.til.input.focus();
      return;
    }
    busy = true;
    go.setAttribute("aria-busy", "true");
    routeStatus.textContent = "Beregner ruten…";
    const slow = window.setTimeout(() => {
      result.innerHTML = `<p class="loading-row"><span class="spinner" aria-hidden="true"></span>Beregner ruten uden lyskryds og den hurtigste rute…</p>`;
    }, 200);
    try {
      const mw = avoidMw.checked ? "&undgaa=motorvej" : "";
      const d = await routeRequest<RouteResponse>(`/api/rute?fra=${a.lon},${a.lat}&til=${b.lon},${b.lat}${mw}`);
      window.clearTimeout(slow);
      show(d, a, b, preserveView);
    } catch (e) {
      window.clearTimeout(slow);
      routeStatus.textContent = "";
      if (last) clear(); // vis ikke en gammel rute som resultat af en fejlet beregning
      const noRoute = e instanceof RouteError && e.kind === "no-route";
      const retry = !(e instanceof RouteError) || ["server", "timeout", "connection"].includes(e.kind);
      const msg = e instanceof RouteError ? e.message : "Ruten kunne ikke vises. Prøv igen.";
      result.innerHTML = `<p class="alert" role="alert"><strong>${noRoute ? "Ingen rute fundet" : "Ruten kunne ikke beregnes"}</strong>${esc(msg)}</p>` +
        (retry ? '<button type="button" class="btn-secondary retry-route" data-act="retry">Prøv igen</button>' : "");
      result.scrollIntoView({ block: "nearest", behavior: "auto" });
    } finally {
      busy = false;
      go.removeAttribute("aria-busy");
      if (again) {
        again = false;
        void calc();
      }
    }
  };

  const show = (d: RouteResponse, a: Addr, b: Addr, preserveView: boolean) => {
    last = { d, a, b };
    const u = d.uden_lyskryds, n = d.normal;
    const same = sameRoute(d);
    const features: GeoJSON.Feature[] = [];
    if (!same) features.push({ type: "Feature", properties: { k: "normal" }, geometry: n.geometri });
    features.push({ type: "Feature", properties: { k: "uden" }, geometry: u.geometri });
    (map.getSource("route") as maplibregl.GeoJSONSource).setData({ type: "FeatureCollection", features });
    visible.uden = visible.normal = true;
    for (const k of ["uden", "normal"] as const) setVisible(k, true);
    markers.fra.setLngLat([a.lon, a.lat]).addTo(map);
    markers.til.setLngLat([b.lon, b.lat]).addTo(map);
    dimIslands(u.oe ? [...new Set(u.oe)] : []);
    document.body.classList.add("has-route");

    const bounds = new maplibregl.LngLatBounds();
    for (const c of [...u.geometri.coordinates, ...(same ? [] : n.geometri.coordinates)]) bounds.extend(c as [number, number]);
    bounds.extend([a.lon, a.lat]).extend([b.lon, b.lat]);
    const fit = () => map.fitBounds(bounds, { padding: mapPadding(56), maxZoom: 15.5, animate: !reducedMotion(), duration: 900 });

    const url = new URL(location.href);
    url.searchParams.set("fra", `${a.lon},${a.lat}`);
    url.searchParams.set("til", `${b.lon},${b.lat}`);
    url.searchParams.set("ft", a.tekst);
    url.searchParams.set("tt", b.tekst);
    if (avoidMw.checked) url.searchParams.set("undgaa", "motorvej");
    else url.searchParams.delete("undgaa");
    history.replaceState(null, "", url);

    const mwNote = avoidMw.checked ? `<p class="note">Ruterne undgår motorveje.</p>` : "";
    result.innerHTML = verdictHtml(u) + `<p class="compare">${esc(compareText(u, n))}</p>` + routesHtml(u, n, same) + noteHtml(u, n, same) + mwNote +
      directionsHtml(u.vejvisning, u.lyskryds === 0 ? "ruten uden lyskryds" : "ruten med færrest lyskryds") +
      `<div><div class="actions"><button type="button" class="btn-secondary" data-act="new">Ny rute</button>` +
      `<button type="button" class="btn-secondary" data-act="share">Del ruten</button>` +
      `<button type="button" class="btn-secondary" data-act="gpx" title="Ruten uden lyskryds som GPX-fil til GPS eller telefon">Hent GPX</button></div>` +
      `<p class="share-toast" role="status"></p><div class="share-manual" hidden><label for="share-link">Kunne ikke kopiere. Kopiér linket manuelt.</label><input id="share-link" aria-label="Kopiér linket manuelt" type="text" readonly /></div></div>`;
    routeStatus.textContent = routeAnnouncement(u);
    // Tastaturfokus skal blive synligt efter beregningen; resultatet ligger lige efter formularen.
    if (!document.activeElement?.matches(":focus-visible")) {
      result.scrollIntoView({ block: "nearest", behavior: reducedMotion() ? "auto" : "smooth" });
    }
    if (!preserveView) fit(); // efter resultatet er tegnet, så polstringen passer til panelets nye højde
  };

  let shareTimer: number | undefined;
  result.addEventListener("click", async (e) => {
    const btn = (e.target as HTMLElement).closest("button");
    if (!btn) return;
    const k = btn.dataset.k as "uden" | "normal" | undefined;
    if (k) {
      const on = btn.getAttribute("aria-pressed") !== "true";
      btn.setAttribute("aria-pressed", String(on));
      btn.querySelector(".r-vis")!.textContent = on ? "Vises" : "Skjult";
      setVisible(k, on);
    } else if (btn.dataset.act === "retry") {
      go.focus();
      void calc();
    } else if (btn.dataset.act === "new") {
      clear();
      fields.fra.set(null);
      fields.til.set(null);
      fields.fra.input.focus();
    } else if (btn.dataset.act === "gpx" && last) {
      downloadGpx(last.d.uden_lyskryds, last.a, last.b);
    } else if (btn.dataset.act === "share" && last && btn.getAttribute("aria-busy") !== "true") {
      const data = { title: `Rute uden lyskryds: ${last.a.tekst} → ${last.b.tekst}`, url: location.href };
      const toast = result.querySelector<HTMLElement>(".share-toast")!;
      const manual = result.querySelector<HTMLElement>(".share-manual")!;
      const input = manual.querySelector("input")!;
      window.clearTimeout(shareTimer);
      toast.textContent = "";
      manual.hidden = true;
      btn.setAttribute("aria-busy", "true");
      const outcome = await shareRoute(navigator, data);
      btn.removeAttribute("aria-busy");
      if (!btn.isConnected) return;
      if (outcome === "copied") {
        toast.textContent = "Link kopieret";
        toast.scrollIntoView({ block: "nearest" });
        shareTimer = window.setTimeout(() => { toast.textContent = ""; }, 3000);
      } else if (outcome === "manual") {
        input.value = data.url;
        manual.hidden = false;
        input.focus();
        input.select();
      }
    }
  });

  const positionBtn = document.getElementById("min-position") as HTMLButtonElement;
  positionBtn.addEventListener("click", async () => {
    if (positionBtn.getAttribute("aria-busy") === "true") return;
    if (picking === "fra") setPicking(null);
    const fra = fields.fra;
    const revision = fra.revision;
    const stillCurrent = () => revision === fra.revision;
    positionBtn.setAttribute("aria-busy", "true");
    fra.setError("");
    try {
      const [lon, lat] = await currentPosition(navigator.geolocation);
      if (!stillCurrent()) return;
      const pt = await roadPoint(lon, lat).catch(() => {
        throw new Error("Positionen kunne ikke slås op på vejnettet. Prøv igen.");
      });
      if (!stillCurrent()) return;
      if (!pt) {
        fra.setError("Din position ligger uden for det danske vejnet eller for langt fra en vej. Skriv en adresse i stedet.");
        return;
      }
      fra.set(pt);
      markers.fra.setLngLat([pt.lon, pt.lat]).addTo(map);
      map.flyTo({ center: [pt.lon, pt.lat], zoom: Math.max(map.getZoom(), 14), padding: mapPadding(56), duration: reducedMotion() ? 0 : 900 });
      if (fields.til.chosen) void calc();
    } catch (e) {
      if (stillCurrent()) fra.setError((e as Error).message);
    } finally {
      positionBtn.removeAttribute("aria-busy");
    }
  });

  fields.fra.onPick = () => (fields.til.chosen ? void calc() : fields.til.input.focus());
  fields.til.onPick = () => (fields.fra.chosen ? void calc() : fields.fra.input.focus());
  form.addEventListener("submit", (e) => {
    e.preventDefault();
    void calc();
  });
  document.getElementById("swap")!.addEventListener("click", () => {
    const f = fields.fra.chosen, fv = fields.fra.input.value;
    const t = fields.til.chosen, tv = fields.til.input.value;
    fields.fra.set(t);
    if (!t) fields.fra.input.value = tv;
    fields.til.set(f);
    if (!f) fields.til.input.value = fv;
    // markørerne følger de valgte punkter
    for (const [k, a] of [["fra", t], ["til", f]] as const) {
      if (a) markers[k].setLngLat([a.lon, a.lat]).addTo(map);
      else markers[k].remove();
    }
    if (last && f && t) void calc();
  });

  // Delt link: ?fra=lon,lat&til=lon,lat&ft=tekst&tt=tekst
  const p = new URLSearchParams(location.search);
  const parse = (v: string | null, t: string | null): Addr | null => {
    const [lon, lat] = (v ?? "").split(",").map(Number);
    return Number.isFinite(lon) && Number.isFinite(lat) && v ? { lon, lat, tekst: t || `${lat.toFixed(5)}, ${lon.toFixed(5)}` } : null;
  };
  const fa = parse(p.get("fra"), p.get("ft")), ta = parse(p.get("til"), p.get("tt"));
  avoidMw.checked = p.get("undgaa") === "motorvej";
  // skift beregner ruten igen, hvis der allerede er en
  avoidMw.addEventListener("change", () => {
    if (last || busy) void calc(); // under en beregning fanger "again" skiftet
  });
  if (fa) fields.fra.set(fa);
  if (ta) fields.til.set(ta);
  if (fa && ta) void calc(opts.preserveInitialView);
}

function downloadGpx(u: Route, a: Addr, b: Addr): void {
  const what = u.lyskryds === 0 ? "uden lyskryds" : `med ${plural(u.lyskryds, "lyskryds", "lyskryds")}`;
  const gpx = routeGpx({
    name: `${a.tekst} til ${b.tekst} (${what})`,
    desc: `Ruten ${what}: ${fmtTime(u.tid_s)}, ${fmtDist(u.distance_m)}.`,
    link: location.href,
    coords: u.geometri.coordinates,
    fra: { lon: a.lon, lat: a.lat, name: a.tekst },
    til: { lon: b.lon, lat: b.lat, name: b.tekst },
    signals: u.lyskryds_kryds ?? u.lyskryds_punkter,
  });
  const url = URL.createObjectURL(new Blob([gpx], { type: "application/gpx+xml" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = gpxFilename(a.tekst, b.tekst);
  document.body.append(link);
  link.click();
  link.remove();
  // iOS Safari læser blobben først, når download-arket vises, så frigiv den sent
  window.setTimeout(() => URL.revokeObjectURL(url), 60_000);
}

function verdictHtml(u: Route): string {
  const sameIsland = !!u.oe && u.oe[0] === u.oe[1];
  if (u.lyskryds === 0) {
    const km = u.oe ? islandKm.get(u.oe[0]) : undefined;
    const where = km ? ` Begge adresser ligger på ${u.oe![0] === 0 ? "den store ø" : "samme ø"} med ${fmtKm(km)} vej uden lyskryds.` : "";
    return `<div class="verdict verdict-go"><div class="plate" aria-hidden="true"><span class="plate-num">0</span><span class="plate-unit">lyskryds</span></div>
      <div class="verdict-text"><p class="verdict-title">Hele vejen uden rødt lys</p><p>Den grønne rute kører ikke gennem et eneste lyskryds.${where}</p></div></div>`;
  }
  const why = sameIsland
    ? "Adresserne ligger på samme ø, men ensrettede veje tvinger ruten gennem lyskryds."
    : "Fra og Til ligger på hver sin ø, så ruten må krydse mindst ét lyskryds.";
  return `<div class="verdict verdict-min"><div class="plate" aria-hidden="true"><span class="plate-num">${nf.format(u.lyskryds)}</span><span class="plate-unit">lyskryds</span></div>
    <div class="verdict-text"><p class="verdict-title">Det går ikke helt uden: mindst ${plural(u.lyskryds, "lyskryds", "lyskryds")}</p><p>${why} Den grønne rute har så få som muligt.</p></div></div>`;
}

function statsHtml(r: Route): string {
  const cls = r.lyskryds === 0 ? "is-zero" : "is-some";
  return `<dl class="r-stats"><div><dt>køretid</dt><dd>${fmtTime(r.tid_s)}</dd></div><div><dt>distance</dt><dd>${fmtDist(r.distance_m)}</dd></div><div><dt>lyskryds</dt><dd class="${cls}">${nf.format(r.lyskryds)}</dd></div></dl>`;
}

function routesHtml(u: Route, n: Route, same: boolean): string {
  const row = (k: string, cls: string, name: string, r: Route) =>
    `<li><button type="button" class="route-row ${cls}" data-k="${k}" aria-pressed="true"><span class="r-line" aria-hidden="true"></span><span class="r-name">${name}</span><span class="r-vis">Vises</span>${statsHtml(r)}</button></li>`;
  const freeName = same ? "Hurtigste rute, og med færrest lyskryds" : u.lyskryds === 0 ? "Uden lyskryds" : "Færrest lyskryds";
  return `<ul class="routes" aria-label="Ruter på kortet. Tryk for at vise eller skjule.">${row("uden", "is-free", freeName, u)}${same ? "" : row("normal", "is-fast", "Hurtigste rute", n)}</ul>`;
}

function noteHtml(u: Route, n: Route, same: boolean): string {
  // Selve sammenligningen står i linjen over ruterne (compare.ts); her kun tegnforklaringen.
  return same ? "" : signalLegend(u);
}

function signalLegend(u: Route): string {
  const free = u.lyskryds > 0 ? `<li><span class="key key-signal" aria-hidden="true"></span><span>Lyskryds på den grønne rute</span></li>` : "";
  return `<ul class="legend legend-route">${free}<li><span class="key key-ring" aria-hidden="true"></span><span>Lyskryds på den hurtigste rute</span></li></ul>`;
}
