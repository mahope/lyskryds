// Ø-info for en valgt adresse (#17): tekst ud fra /api/oe.
import { fmtDist, fmtKm, fmtTime, nf, plural } from "./util.ts";

type Way = { oe: number; km: number; tid_s: number; distance_m: number; lyskryds: number };
export type IslandInfo = {
  oe: number | null;
  km: number;
  andel: number;
  oer: number;
  til_stoerre_oe: Way | null;
  til_stor_oe: Way | null;
};

const way = (w: Way) => `${plural(w.lyskryds, "lyskryds", "lyskryds")}, ${fmtTime(w.tid_s)}, ${fmtDist(w.distance_m)}`;

/** Største ø, der kan vises helt i oplandet (svarer til OPLAND_HELE_OE_MAX_KM i api/main.py). */
export const OPLAND_HELE_OE_MAX_KM = 2000;

export type OplandProps = { minutter: number | null; km: number; kanter: number; oe: number | null };

/** Opsummering af oplandet (#18): hvor meget vej man når uden at køre gennem et lyskryds. */
export function oplandText(p: OplandProps): string {
  if (p.km <= 0) return "Herfra kan du ikke køre nogen vegne uden at passere et lyskryds.";
  if (p.minutter === null) return `Uden tidsloft: ${fmtKm(p.km)} vej, du kan nå herfra uden lyskryds.`;
  return `${fmtKm(p.km)} vej inden for ${p.minutter}\u00a0min uden lyskryds.`;
}

export function islandText(d: IslandInfo): string {
  if (d.oe === null) return "";
  if (d.oe === -1) return "Ligger på en kort stump mellem to lyskryds.";
  if (d.oe === 0) {
    const share = Math.round(d.andel * 100);
    return `Ligger på den store ø: ${fmtKm(d.km)} vej uden lyskryds (${share} % af vejene).`;
  }
  const parts = [`Ligger på ø nr. ${nf.format(d.oe + 1)} af ${nf.format(d.oer)} med ${fmtKm(d.km)} vej uden lyskryds.`];
  const bigger = d.til_stoerre_oe, big = d.til_stor_oe;
  if (bigger && bigger.oe !== 0)
    parts.push(`Til nærmeste større ø (nr. ${nf.format(bigger.oe + 1)}, ${fmtKm(bigger.km)} vej): ${way(bigger)}.`);
  parts.push(big ? `Til den store ø: ${way(big)}.` : "Der er ingen vejforbindelse til den store ø.");
  return parts.join(" ");
}
