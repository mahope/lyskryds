import assert from "node:assert/strict";
import { test } from "node:test";
import { type District, islandLine, islandName, pct, perHundred, topBy } from "./insight-data.ts";

const NB = " ";
const d = (navn: string, fragmentering: number, lyskryds_pr_100km: number): District =>
  ({ navn, km: 100, lyskryds: 1, lyskryds_pr_100km, oer: 1, fragmentering, andel_stor_oe: 1 });

test("formater", () => {
  assert.equal(pct(0.602), `60${NB}%`);
  assert.equal(perHundred(45.44), "45,4");
  assert.equal(perHundred(0), "0,0");
  assert.equal(islandName(0), "Den store ø");
  assert.equal(islandName(1), "Ø nr. 2");
  assert.equal(islandLine({ oe: 1, km: 681.4, distrikter: ["5900 Rudkøbing", "5953 Tranekær"] }),
    `681${NB}km vej: 5900 Rudkøbing, 5953 Tranekær`);
});

test("top efter nøgle, lige værdier efter navn på dansk", () => {
  const rows = [d("5700 Svendborg", 0.3, 5), d("5000 Odense C", 0.6, 45), d("5990 Ærø", 0.3, 0), d("5800 Nyborg", 0.3, 9)];
  assert.deepEqual(topBy(rows, "fragmentering", 3).map((r) => r.navn), ["5000 Odense C", "5700 Svendborg", "5800 Nyborg"]);
  assert.deepEqual(topBy(rows, "lyskryds_pr_100km", 2).map((r) => r.navn), ["5000 Odense C", "5800 Nyborg"]);
  assert.equal(rows[0].navn, "5700 Svendborg"); // input ændres ikke
});
