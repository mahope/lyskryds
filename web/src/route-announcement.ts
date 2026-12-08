// En kort status til skærmlæsere, uafhængigt af det visuelle rutepanel.
import { fmtDist, fmtTime, plural } from "./util.ts";

export function routeAnnouncement(r: { lyskryds: number; tid_s: number; distance_m: number }): string {
  const kryds = r.lyskryds === 0 ? "uden lyskryds" : `mindst ${plural(r.lyskryds, "lyskryds", "lyskryds")}`;
  return `Rute fundet: ${kryds}, ${fmtTime(r.tid_s)}, ${fmtDist(r.distance_m)}.`;
}
