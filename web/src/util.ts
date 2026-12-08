// Fælles formater, kortpolstring og ø-opslag.

const NBSP = "\u00a0";
export const nf = new Intl.NumberFormat("da-DK");
const nf1 = new Intl.NumberFormat("da-DK", { maximumFractionDigits: 1 });

export function fmtTime(s: number): string {
  const m = Math.max(1, Math.round(s / 60));
  return m < 60 ? `${m}${NBSP}min` : `${Math.floor(m / 60)}${NBSP}t ${m % 60}${NBSP}min`;
}

export function fmtDist(m: number): string {
  return m < 1000 ? `${nf.format(Math.round(m / 10) * 10)}${NBSP}m` : `${nf1.format(m / 1000)}${NBSP}km`;
}

export function fmtKm(km: number): string {
  return km < 1 ? `${nf.format(Math.round(km * 1000))}${NBSP}m` : `${nf.format(Math.round(km))}${NBSP}km`;
}

export function plural(n: number, one: string, many: string): string {
  return `${nf.format(n)}${NBSP}${n === 1 ? one : many}`;
}

export function esc(s: string): string {
  return s.replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
}

export const isMobile = () => window.matchMedia("(max-width: 720px)").matches;
export const reducedMotion = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;

/** Den del af kortet panelet dækker, så ruter og øer ikke gemmer sig bag det. */
export function mapPadding(extra = 48): { top: number; right: number; bottom: number; left: number } {
  const panel = document.getElementById("panel")!.getBoundingClientRect();
  if (isMobile()) {
    const bottom = Math.min(panel.height, window.innerHeight * 0.62);
    return { top: extra, right: extra * 0.75, bottom: bottom + extra * 0.75, left: extra * 0.75 };
  }
  return { top: extra, right: extra + 40, bottom: extra + 24, left: panel.right + extra };
}

/** Ø-id -> km vej, fyldt når islands.geojson er hentet. */
export const islandKm = new Map<number, number>();
export const totals = { km: 0, islands: 0 };
