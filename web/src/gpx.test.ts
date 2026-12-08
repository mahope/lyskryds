// Kør: pnpm test (node --test med indbygget TypeScript-stripping)
import assert from "node:assert/strict";
import { test } from "node:test";
import { gpxFilename, routeGpx } from "./gpx.ts";

const input = {
  name: "Torvet 1 → Østergade 1 <uden lyskryds>",
  desc: "0 lyskryds & 50 min",
  link: "https://lyskryds.mahoje.dk/?fra=1,2&til=3,4",
  coords: [[10.790238, 55.312702], [10.5, 55.4], [9.735533, 55.504578]],
  fra: { lon: 10.790238, lat: 55.312702, name: "Torvet 1, 5800 Nyborg" },
  til: { lon: 9.735533, lat: 55.504578, name: "Østergade 1, 5500 Middelfart" },
  signals: [[10.1, 55.3]],
  time: new Date("2026-12-08T12:00:00Z"),
};

test("GPX har spor, waypoints og escapet tekst", () => {
  const g = routeGpx(input);
  assert.match(g, /^<\?xml version="1.0" encoding="UTF-8"\?>\n<gpx version="1.1"/);
  assert.equal((g.match(/<trkpt /g) ?? []).length, 3);
  assert.equal((g.match(/<wpt /g) ?? []).length, 3);
  assert.ok(g.includes('<trkpt lat="55.312702" lon="10.790238"/>'));
  assert.ok(g.includes("&lt;uden lyskryds&gt;"));
  assert.ok(g.includes("0 lyskryds &amp; 50 min"));
  assert.ok(g.includes('href="https://lyskryds.mahoje.dk/?fra=1,2&amp;til=3,4"'));
  assert.ok(g.includes("<time>2026-12-08T12:00:00.000Z</time>"));
  assert.ok(g.includes("<name>Til: Østergade 1, 5500 Middelfart</name>"));
  assert.ok(!/&(?!amp;|lt;|gt;|quot;|apos;)/.test(g), "ingen rå &");
});

test("filnavn er læsbart og beholder æøå", () => {
  assert.equal(gpxFilename("Torvet 1, 5800 Nyborg", "Østergade 1, 5500 Middelfart"),
    "lyskryds-torvet-1-5800-nyborg-til-østergade-1-5500-middelfart.gpx");
  assert.equal(gpxFilename("Nær Ågade 2", "Vej ved 55,38383° N"), "lyskryds-ågade-2-til-vej-ved-55-38383-n.gpx");
  assert.equal(gpxFilename("", "???"), "lyskryds-fra-til-til.gpx");
  assert.equal(gpxFilename("H.C. Andersens Allé 1", "Ærøvej 2"), "lyskryds-h-c-andersens-alle-1-til-ærøvej-2.gpx");
});

test("elementerne står i GPX 1.1-skemaets rækkefølge", () => {
  const g = routeGpx(input);
  const pos = ["<metadata>", "<wpt ", "<trk>"].map((t) => g.indexOf(t));
  assert.ok(pos.every((p) => p > 0));
  assert.deepEqual([...pos].sort((a, b) => a - b), pos);
  assert.ok(g.lastIndexOf("<wpt ") < g.indexOf("<trk>"));
});
