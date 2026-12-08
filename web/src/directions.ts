// Vejvisning (#15): trinene fra /api/rute ("vejvisning") som en foldbar, nummereret liste.
// Ingen DOM eller MapLibre, så den kan testes med node.
import { esc, fmtDist } from "./util.ts";

export type Step = { tekst: string; navn: string | null; m: number };

/** Liste over trin; korte ruter (ét trin) får ingen liste. */
export function directionsHtml(steps: Step[] | undefined, label: string): string {
  if (!steps || steps.length < 2) return "";
  const items = steps
    .map((s) => `<li><span class="d-text">${esc(s.tekst)}</span><span class="d-dist">${fmtDist(s.m)}</span></li>`)
    .join("");
  return `<details class="directions"><summary>Vejvisning for ${esc(label)} (${steps.length} trin)</summary>` +
    `<ol>${items}<li class="d-end"><span class="d-text">Du er fremme</span></li></ol></details>`;
}
