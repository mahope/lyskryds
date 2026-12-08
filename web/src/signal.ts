import { nf } from "./util.ts";

// OSM-dataene indeholder klyngernes koordinater og (eventuelt) antal signalnoder.
export function signalDetails(lon: number, lat: number, properties: { n?: number }) {
  const n = properties.n;
  return {
    href: `https://www.openstreetmap.org/?mlat=${lat}&mlon=${lon}#map=19/${lat}/${lon}`,
    count: n === undefined ? "" : `${nf.format(n)} signalnode${n === 1 ? "" : "r"} i klyngen.`,
  };
}
