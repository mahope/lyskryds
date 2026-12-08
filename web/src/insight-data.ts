// Data og formatering til indsigt-siden (#20). Ingen DOM, så den kan testes med node.
import { fmtKm, nf } from "./util.ts";

export type District = {
  navn: string; km: number; lyskryds: number; lyskryds_pr_100km: number;
  oer: number; fragmentering: number; andel_stor_oe: number;
  lon?: number; lat?: number;
};
export type Insight = {
  region: string | null; built: string | null; veje_km: number | null; lyskryds: number | null;
  oer: number | null; stoerste_oe_andel: number | null; min_km: number;
  distrikter: District[]; top_oer: { oe: number; km: number; distrikter: string[] }[];
};

const nf1 = new Intl.NumberFormat("da-DK", { maximumFractionDigits: 1, minimumFractionDigits: 1 });

export const pct = (x: number) => `${nf.format(Math.round(x * 100))} %`;
export const perHundred = (x: number) => nf1.format(x);

/** De n distrikter med højest værdi; lige værdier sorteres efter navn. */
export function topBy(rows: District[], key: "fragmentering" | "lyskryds_pr_100km", n: number): District[] {
  return [...rows].sort((a, b) => b[key] - a[key] || a.navn.localeCompare(b.navn, "da")).slice(0, n);
}

export function islandName(i: number): string {
  return i === 0 ? "Den store ø" : `Ø nr. ${nf.format(i + 1)}`;
}

export function islandLine(o: { oe: number; km: number; distrikter: string[] }): string {
  const where = o.distrikter.length ? `: ${o.distrikter.join(", ")}` : "";
  return `${fmtKm(o.km)} vej${where}`;
}

export type SortKey = "navn" | "km" | "lyskryds" | "lyskryds_pr_100km" | "oer" | "fragmentering";
export type SortDirection = "ascending" | "descending";

export function filterDistricts(rows: District[], query: string): District[] {
  const q = query.trim().toLocaleLowerCase("da-DK");
  return rows.filter(r => r.navn.toLocaleLowerCase("da-DK").includes(q));
}

export function sortDistricts(rows: District[], key: SortKey, direction: SortDirection): District[] {
  const sign = direction === "ascending" ? 1 : -1;
  return [...rows].sort((a, b) => {
    const byName = a.navn.localeCompare(b.navn, "da");
    return key === "navn" ? sign * byName : sign * (a[key] - b[key]) || byName;
  });
}

export function districtHref(r: District): string | null {
  const {lon, lat} = r;
  if (lon === undefined || lat === undefined || !Number.isFinite(lon) || !Number.isFinite(lat)
      || Math.abs(lon) > 180 || Math.abs(lat) > 85) return null;
  return `/#12/${lat}/${lon}`;
}
