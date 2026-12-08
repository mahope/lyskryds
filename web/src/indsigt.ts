// Indsigt-siden (#20): fragmentering pr. postdistrikt og de største lyskryds-fri øer.
import "@fontsource-variable/overpass";
import "./indsigt.css";
import { setupTheme } from "./theme";
import { type District, type Insight, islandLine, islandName, pct, perHundred, topBy } from "./insight-data";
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

type Col = { key: string; name: string; cell: (r: District) => string | HTMLElement; num: boolean; minor?: boolean };

function table(t: HTMLTableElement, rows: District[], highlight: "fragmentering" | "lyskryds_pr_100km" | null) {
  const all: Col[] = [
    { key: "navn", name: "Postdistrikt", cell: (r) => r.navn, num: false },
    { key: "km", name: "Vej", cell: (r) => fmtKm(r.km), num: true, minor: true },
    { key: "lyskryds", name: "Lyskryds", cell: (r) => nf.format(r.lyskryds), num: true },
    { key: "lyskryds_pr_100km", name: "Pr. 100 km", num: true, minor: highlight === "fragmentering",
      cell: (r) => highlight === "lyskryds_pr_100km"
        ? bar(r.lyskryds_pr_100km, rows[0]?.lyskryds_pr_100km ?? 0, perHundred(r.lyskryds_pr_100km))
        : perHundred(r.lyskryds_pr_100km) },
    { key: "oer", name: "Øer", cell: (r) => nf.format(r.oer), num: true, minor: true },
    { key: "fragmentering", name: "Opdelt", num: true, minor: highlight === "lyskryds_pr_100km",
      cell: (r) => highlight === "fragmentering" ? bar(r.fragmentering, 1, pct(r.fragmentering)) : pct(r.fragmentering) },
  ];
  // Den kolonne, tabellen er sorteret efter, står lige efter navnet, så den ses på mobil;
  // de mindre vigtige kolonner skjules på smalle skærme (CSS-klassen minor).
  const cols = highlight ? [all[0], all.find((c) => c.key === highlight)!, ...all.slice(1).filter((c) => c.key !== highlight)] : all;
  const cls = (c: Col) => [c.num ? "num" : "", highlight && c.minor ? "minor" : ""].filter(Boolean).join(" ") || undefined;
  const head = el("tr");
  for (const c of cols) {
    const th = el("th", c.name, cls(c));
    th.scope = "col";
    head.append(th);
  }
  const body = el("tbody");
  for (const r of rows) {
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
