// Prisen for at undgå lyskryds (#23): én sammenligningslinje over de to ruter.
// Ren funktion uden DOM, så den kan testes med node.
import { fmtDist, fmtTime, plural } from "./util.ts";

export type RouteStat = { tid_s: number; distance_m: number; lyskryds: number };

const MIN_DIST_M = 50; // under det er afstandsforskellen støj

/** Teksten (almindelig tekst, ikke HTML) til sammenligningslinjen. */
export function compareText(u: RouteStat, n: RouteStat): string {
  const saved = n.lyskryds - u.lyskryds;
  if (saved <= 0) {
    return u.lyskryds === 0
      ? "Samme rute: den hurtigste har ingen lyskryds"
      : `Samme rute: den hurtigste har allerede færrest muligt (${plural(u.lyskryds, "lyskryds", "lyskryds")})`;
  }
  const fewer = `${plural(saved, "lyskryds", "lyskryds")} færre`;
  const dt = u.tid_s - n.tid_s;
  if (dt <= 0) {
    return `${u.lyskryds === 0 ? "Ruten uden lyskryds" : "Ruten med færrest lyskryds"} er også hurtigst: ${fewer}`;
  }
  const head = u.lyskryds === 0 ? "Uden lyskryds" : `Mindst ${plural(u.lyskryds, "lyskryds", "lyskryds")}`;
  return `${head}: ${costText(dt, u.distance_m - n.distance_m)}, men ${fewer}`;
}

/** "3 min og 2,1 km længere", "5 min længere og 400 m kortere" osv. dt er altid > 0. */
function costText(dt: number, dd: number): string {
  const time = dt < 60 ? "under et minut" : fmtTime(dt);
  if (Math.abs(dd) < MIN_DIST_M) return `${time} længere`;
  const dist = fmtDist(Math.abs(dd));
  return dd > 0 ? `${time} og ${dist} længere` : `${time} længere og ${dist} kortere`;
}
