// Data og formatering til indsigt-siden (#20). Ingen DOM, så den kan testes med node.
import { fmtKm, nf } from "./util.ts";

export type District = {
  navn: string; km: number; lyskryds: number; lyskryds_pr_100km: number;
  oer: number; fragmentering: number; andel_stor_oe: number;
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
