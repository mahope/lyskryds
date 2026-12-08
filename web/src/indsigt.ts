// Indsigt-siden (#20): fragmentering pr. postdistrikt og de største lyskryds-fri øer.
import "@fontsource-variable/overpass";
import "./indsigt.css";
import { type District, type Insight, islandLine, islandName, pct, perHundred, topBy } from "./insight-data";
import { fmtKm, nf } from "./util";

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

function table(t: HTMLTableElement, rows: District[], highlight: "fragmentering" | "lyskryds_pr_100km" | null) {
  const cols: [string, (r: District) => string | HTMLElement, boolean][] = [
    ["Postdistrikt", (r) => r.navn, false],
    ["Vej", (r) => fmtKm(r.km), true],
    ["Lyskryds", (r) => nf.format(r.lyskryds), true],
    ["Pr. 100 km", (r) => highlight === "lyskryds_pr_100km"
      ? bar(r.lyskryds_pr_100km, rows[0]?.lyskryds_pr_100km ?? 0, perHundred(r.lyskryds_pr_100km))
      : perHundred(r.lyskryds_pr_100km), true],
    ["Øer", (r) => nf.format(r.oer), true],
    ["Opdelt", (r) => highlight === "fragmentering"
      ? bar(r.fragmentering, 1, pct(r.fragmentering)) : pct(r.fragmentering), true],
  ];
  const head = el("tr");
  for (const [name, , num] of cols) {
    const th = el("th", name, num ? "num" : undefined);
    th.scope = "col";
    head.append(th);
  }
  const body = el("tbody");
  for (const r of rows) {
    const tr = el("tr");
    cols.forEach(([, f, num], i) => {
      const cell = i === 0 ? el("th") : el("td");
      if (i === 0) (cell as HTMLTableCellElement).scope = "row";
      if (num) cell.className = "num";
      const v = f(r);
      if (typeof v === "string") cell.textContent = v; else cell.append(v);
      tr.append(cell);
    });
    body.append(tr);
  }
  const thead = el("thead");
  thead.append(head);
  t.replaceChildren(thead, body);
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

    table(document.getElementById("frag") as HTMLTableElement, topBy(d.distrikter, "fragmentering", TOP), "fragmentering");
    table(document.getElementById("taet") as HTMLTableElement, topBy(d.distrikter, "lyskryds_pr_100km", TOP), "lyskryds_pr_100km");
    const all = [...d.distrikter].sort((a, b) => a.navn.localeCompare(b.navn, "da"));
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
      `er ikke med.${built ? ` Data fra OpenStreetMap pr. ${built}.` : ""}`;
  } catch {
    document.getElementById("fejl")!.hidden = false;
    document.getElementById("key")!.replaceChildren();
  }
}

main();
