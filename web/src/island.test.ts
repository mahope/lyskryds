import assert from "node:assert/strict";
import { test } from "node:test";
import { islandText, oplandText } from "./island.ts";

const NB = " ";
const base = { km: 1.2, andel: 0.0001, oer: 452, til_stoerre_oe: null, til_stor_oe: null };
const big = { oe: 0, km: 6814.6, tid_s: 149, distance_m: 1508, lyskryds: 4 };

test("den store ø og stumper", () => {
  assert.equal(islandText({ ...base, oe: 0, km: 6814.6, andel: 0.798 }),
    `Ligger på den store ø: 6.815${NB}km vej uden lyskryds (80 % af vejene).`);
  assert.equal(islandText({ ...base, oe: -1 }), "Ligger på en kort stump mellem to lyskryds.");
  assert.equal(islandText({ ...base, oe: null }), "");
});

test("lille ø med vej til en større og til den store", () => {
  const t = islandText({ ...base, oe: 184, km: 0.4, til_stor_oe: big,
    til_stoerre_oe: { oe: 104, km: 0.9, tid_s: 41, distance_m: 275, lyskryds: 1 } });
  assert.equal(t, `Ligger på ø nr. 185 af 452 med 400${NB}m vej uden lyskryds. ` +
    `Til nærmeste større ø (nr. 105, 900${NB}m vej): 1${NB}lyskryds, 1${NB}min, 280${NB}m. ` +
    `Til den store ø: 4${NB}lyskryds, 2${NB}min, 1,5${NB}km.`);
});

test("nærmeste større ø er den store: nævnes én gang", () => {
  const t = islandText({ ...base, oe: 1, km: 681, til_stor_oe: big, til_stoerre_oe: big });
  assert.ok(!t.includes("nærmeste større"));
  assert.ok(t.includes("Til den store ø"));
});

test("ingen vejforbindelse", () => {
  assert.ok(islandText({ ...base, oe: 3, km: 221 }).endsWith("Der er ingen vejforbindelse til den store ø."));
});

test("opland med og uden tidsloft", () => {
  assert.equal(oplandText({ minutter: 10, km: 190.6, kanter: 1679, oe: 0 }), `191${NB}km vej inden for 10${NB}min uden lyskryds.`);
  assert.equal(oplandText({ minutter: null, km: 525.5, kanter: 2114, oe: 1 }),
    `Uden tidsloft: 526${NB}km vej, du kan nå herfra uden lyskryds.`);
  assert.ok(oplandText({ minutter: 5, km: 0, kanter: 0, oe: -1 }).includes("ikke køre nogen vegne"));
});
