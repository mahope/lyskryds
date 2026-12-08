// GPX 1.1 af ruten uden lyskryds, så den kan åbnes i fx OsmAnd eller Garmin.
// Selvstændigt modul uden imports, så det kan testes direkte med `node --test`.

export type GpxPoint = { lon: number; lat: number; name: string };

export type GpxInput = {
  name: string;
  desc: string;
  link: string;
  coords: number[][]; // [lon, lat]
  fra: GpxPoint;
  til: GpxPoint;
  signals: number[][]; // [lon, lat] for lyskryds, der ikke kunne undgås
  time?: Date;
};

const xml = (s: string) =>
  s.replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&apos;" })[c]!);

const ll = (lon: number, lat: number) => `lat="${lat.toFixed(6)}" lon="${lon.toFixed(6)}"`;

export function routeGpx(r: GpxInput): string {
  const wpt = (lon: number, lat: number, name: string, sym: string) =>
    `  <wpt ${ll(lon, lat)}><name>${xml(name)}</name><sym>${sym}</sym></wpt>`;
  const lines = [
    `<?xml version="1.0" encoding="UTF-8"?>`,
    `<gpx version="1.1" creator="Lyskryds" xmlns="http://www.topografix.com/GPX/1/1">`,
    `  <metadata>`,
    `    <name>${xml(r.name)}</name>`,
    `    <desc>${xml(r.desc)}</desc>`,
    `    <link href="${xml(r.link)}"><text>Lyskryds</text></link>`,
    `    <time>${(r.time ?? new Date()).toISOString()}</time>`,
    `  </metadata>`,
    wpt(r.fra.lon, r.fra.lat, `Fra: ${r.fra.name}`, "Flag, Green"),
    wpt(r.til.lon, r.til.lat, `Til: ${r.til.name}`, "Flag, Red"),
    ...r.signals.map(([lon, lat]) => wpt(lon, lat, "Lyskryds", "Danger Area")),
    `  <trk>`,
    `    <name>${xml(r.name)}</name>`,
    `    <trkseg>`,
    ...r.coords.map(([lon, lat]) => `      <trkpt ${ll(lon, lat)}/>`),
    `    </trkseg>`,
    `  </trk>`,
    `</gpx>`,
    ``,
  ];
  return lines.join("\n");
}

/** Filnavn som "lyskryds-torvet-1-5800-nyborg-til-østergade-1-5500-middelfart.gpx". */
export function gpxFilename(fra: string, til: string): string {
  const slug = (s: string) =>
    s
      .toLowerCase()
      .normalize("NFD").replace(/a\u030a/g, "å").replace(/[\u0300-\u036f]/g, "")
      .replace(/^nær /, "")
      .replace(/[^a-z0-9æøå]+/g, "-").replace(/^-|-$/g, "")
      .slice(0, 40).replace(/-$/, "");
  return `lyskryds-${slug(fra) || "fra"}-til-${slug(til) || "til"}.gpx`;
}
