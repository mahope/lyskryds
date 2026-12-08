// Indsigt-siden (#20): fragmentering pr. postdistrikt og de største lyskryds-fri øer.
import "@fontsource-variable/overpass";
import "./indsigt.css";
import { type District, type Insight, type SortKey, type SortDirection, districtHref, filterDistricts, sortDistricts, islandLine, islandName, pct, perHundred, topBy } from "./insight-data";
import { setupTheme } from "./theme";
import { fmtKm, nf } from "./util";

setupTheme();

const TOP = 12;

function el<K extends keyof HTMLElementTagNameMap>(tag: K, text?: string, cls?: string): HTMLElementTagNameMap[K] {
  const e = document.createElement(tag);
  if (text !== undefined) e.textContent = text;
  if (cls) e.className = cls;
  return e;
}

function bar(value: number, max: number, label: string): HTMLElement {
  const wrap = el("span", undefined, "bar");
  const fill = el("span", undefined, "bar-fill");
  fill.style.width = `${max > 0 ? Math.max(2, (value / max) * 100) : 0}%`;
  wrap.append(fill, el("span", label, "bar-label"));
  return wrap;
}

type Col = { key: SortKey; name: string; cell: (r: District) => string | HTMLElement; num: boolean; minor?: boolean };

function districtName(r: District): string | HTMLElement {
  const href = districtHref(r);
  if (!href) return r.navn;
  const a = el("a", r.navn);
  a.href = href;
  a.title = `Vis ${r.navn} på kortet`;
  return a;
}

function chart(rows: District[]) {
  const list = document.getElementById("fragment-diagram")!;
  list.replaceChildren(...rows.map(r => {
    const li = el("li");
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("viewBox", "0 0 100 12");
    svg.setAttribute("preserveAspectRatio", "none");
    svg.setAttribute("aria-hidden", "true");
    const rect = document.createElementNS(svg.namespaceURI, "rect");
    rect.setAttribute("width", String(r.fragmentering * 100));
    rect.setAttribute("height", "12");
    svg.append(rect);
    const name = el("span");
    name.append(districtName(r));
    li.append(name, svg, el("span", pct(r.fragmentering), "num"));
    return li;
  }));
}

function table(t: HTMLTableElement, rows: District[], highlight: "fragmentering" | "lyskryds_pr_100km" | null) {
  const maxDensity = Math.max(0, ...rows.map(r => r.lyskryds_pr_100km));
  const all: Col[] = [
    { key: "navn", name: "Postdistrikt", cell: districtName, num: false },
    { key: "km", name: "Vej", cell: (r) => fmtKm(r.km), num: true, minor: true },
    { key: "lyskryds", name: "Lyskryds", cell: (r) => nf.format(r.lyskryds), num: true },
    { key: "lyskryds_pr_100km", name: "Pr. 100 km", num: true, minor: highlight === "fragmentering",
      cell: (r) => highlight === "lyskryds_pr_100km"
        ? bar(r.lyskryds_pr_100km, maxDensity, perHundred(r.lyskryds_pr_100km))
        : perHundred(r.lyskryds_pr_100km) },
    { key: "oer", name: "Øer", cell: (r) => nf.format(r.oer), num: true, minor: true },
    { key: "fragmentering", name: "Opdelt", num: true, minor: highlight === "lyskryds_pr_100km",
      cell: (r) => highlight === "fragmentering" ? bar(r.fragmentering, 1, pct(r.fragmentering)) : pct(r.fragmentering) },
  ];
  // Den kolonne, tabellen er sorteret efter, står lige efter navnet, så den ses på mobil;
  // de mindre vigtige kolonner skjules på smalle skærme (CSS-klassen minor).
  const cols = highlight ? [all[0], all.find((c) => c.key === highlight)!, ...all.slice(1).filter((c) => c.key !== highlight)] : all;
  const cls = (c: Col) => [c.num ? "num" : "", highlight && c.minor ? "minor" : ""].filter(Boolean).join(" ") || undefined;
  let key: SortKey = highlight ?? "navn";
  let direction: SortDirection = highlight ? "descending" : "ascending";
  const filter = highlight ? null : document.getElementById("distriktsfilter") as HTMLInputElement;
  const count = highlight ? null : document.getElementById("antal")!;
  const head = el("tr");
  const headers = new Map<SortKey, HTMLTableCellElement>();
  const body = el("tbody");

  function render() {
    for (const [k, th] of headers) {
      if (k === key) th.setAttribute("aria-sort", direction);
      else th.removeAttribute("aria-sort");
      th.querySelector(".sort-icon")!.textContent = k === key ? (direction === "ascending" ? "↑" : "↓") : "↕";
    }
    const shown = sortDistricts(filterDistricts(rows, filter?.value ?? ""), key, direction);
    if (count) count.textContent = `${nf.format(shown.length)} af ${nf.format(rows.length)} distrikter`;
    body.replaceChildren();
    for (const r of shown) {
      const tr = el("tr");
      cols.forEach((c, i) => {
        const cell = i === 0 ? el("th") : el("td");
        if (i === 0) (cell as HTMLTableCellElement).scope = "row";
        const k = cls(c);
        if (k) cell.className = k;
        const v = c.cell(r);
        if (typeof v === "string") cell.textContent = v; else cell.append(v);
        tr.append(cell);
      });
      body.append(tr);
    }
    if (!shown.length) {
      const tr = el("tr");
      const td = el("td", "Ingen distrikter matcher. Prøv et andet postnummer eller bynavn.");
      td.colSpan = cols.length;
      td.className = "empty";
      tr.append(td);
      body.append(tr);
    }
  }

  for (const c of cols) {
    const th = el("th", undefined, cls(c));
    th.scope = "col";
    const button = el("button", c.name);
    button.type = "button";
    const icon = el("span", undefined, "sort-icon");
    icon.setAttribute("aria-hidden", "true");
    button.append(icon);
    button.addEventListener("click", () => {
      direction = c.key === key
        ? (direction === "ascending" ? "descending" : "ascending")
        : (c.num ? "descending" : "ascending");
      key = c.key;
      render();
    });
    th.append(button);
    headers.set(c.key, th);
    head.append(th);
  }
  const thead = el("thead");
  thead.append(head);
  t.replaceChildren(thead, body);
  if (filter) {
    filter.disabled = false;
    filter.addEventListener("input", render);
  }
  render();
}

async function main() {
  try {
    const r = await fetch("/api/indsigt");
    if (!r.ok) throw new Error(String(r.status));
    const d = (await r.json()) as Insight;

    const key = document.getElementById("key")!;
    const facts: [string, string][] = [];
    if (d.veje_km !== null) facts.push(["Kørbare veje", fmtKm(d.veje_km)]);
    if (d.lyskryds !== null) facts.push(["Lyskryds", nf.format(d.lyskryds)]);
    if (d.oer !== null) facts.push(["Lyskryds-fri øer", nf.format(d.oer)]);
    if (d.stoerste_oe_andel !== null) facts.push(["Vej på den største ø", pct(d.stoerste_oe_andel)]);
    key.replaceChildren(...facts.map(([k, v]) => {
      const div = el("div");
      div.append(el("dt", k), el("dd", v));
      return div;
    }));
    key.removeAttribute("aria-busy");

    chart(topBy(d.distrikter, "fragmentering", 15));
    table(document.getElementById("frag") as HTMLTableElement, topBy(d.distrikter, "fragmentering", TOP), "fragmentering");
    table(document.getElementById("taet") as HTMLTableElement, topBy(d.distrikter, "lyskryds_pr_100km", TOP), "lyskryds_pr_100km");
    const all = d.distrikter;
    table(document.getElementById("alle") as HTMLTableElement, all, null);
    document.getElementById("alle-h")!.textContent = `Alle ${nf.format(all.length)} postdistrikter`;

    document.getElementById("oer")!.replaceChildren(...d.top_oer.map((o) => {
      const li = el("li");
      li.append(el("strong", islandName(o.oe)), document.createTextNode(` ${islandLine(o)}`));
      return li;
    }));

    const built = d.built ? new Date(d.built).toLocaleDateString("da-DK", { day: "numeric", month: "long", year: "numeric" }) : null;
    document.getElementById("method")!.textContent =
      `Sådan er det regnet: hver vej hører til postdistriktet for den nærmeste adresse, og et lyskryds ` +
      `tæller én gang, også når det har flere signaler. Distrikter med under ${nf.format(d.min_km)} km vej ` +
      `er ikke med. Et distrikt, der strækker sig over to øer, tæller som opdelt, også når lyskrydset ` +
      `ligger lige ved grænsen (fx Kerteminde, hvor Hindsholm er sin egen ø).` +
      `${built ? ` Data fra OpenStreetMap pr. ${built}.` : ""}`;
  } catch {
    document.getElementById("fejl")!.hidden = false;
    const key = document.getElementById("key")!;
    key.replaceChildren();
    key.removeAttribute("aria-busy");
    for (const s of document.querySelectorAll("main section")) (s as HTMLElement).hidden = true;
  }
}

main();
