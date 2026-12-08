import assert from "node:assert/strict";
import { test } from "node:test";
import { compareText } from "./compare.ts";

const N = " ";
const r = (tid_s: number, distance_m: number, lyskryds: number) => ({ tid_s, distance_m, lyskryds });

test("længere tid og distance, færre lyskryds", () => {
  assert.equal(compareText(r(780, 14100, 0), r(600, 12000, 5)),
    `Uden lyskryds: 3${N}min og 2,1${N}km længere, men 5${N}lyskryds færre`);
});

test("ental: ét lyskryds færre", () => {
  assert.equal(compareText(r(720, 5000, 0), r(600, 4000, 1)),
    `Uden lyskryds: 2${N}min og 1${N}km længere, men 1${N}lyskryds færre`);
});

test("under et minut", () => {
  assert.equal(compareText(r(630, 5000, 0), r(600, 4000, 2)),
    `Uden lyskryds: under et minut og 1${N}km længere, men 2${N}lyskryds færre`);
});

test("kortere distance men længere tid", () => {
  assert.equal(compareText(r(900, 11600, 0), r(600, 12000, 3)),
    `Uden lyskryds: 5${N}min længere og 400${N}m kortere, men 3${N}lyskryds færre`);
});

test("distanceforskel under 50 m udelades, og timer vises", () => {
  assert.equal(compareText(r(4200, 50020, 0), r(600, 50000, 2)),
    `Uden lyskryds: 1${N}t 0${N}min længere, men 2${N}lyskryds færre`);
});

test("samme rute uden lyskryds", () => {
  assert.equal(compareText(r(600, 4000, 0), r(600, 4000, 0)), "Samme rute: den hurtigste har ingen lyskryds");
});

test("samme rute men ikke uden lyskryds", () => {
  assert.equal(compareText(r(600, 4000, 3), r(600, 4000, 3)),
    `Samme rute: den hurtigste har allerede færrest muligt (3${N}lyskryds)`);
});

test("ruten uden lyskryds er også hurtigst", () => {
  assert.equal(compareText(r(590, 4100, 0), r(600, 4000, 2)),
    `Ruten uden lyskryds er også hurtigst: 2${N}lyskryds færre`);
});

test("ruten med færrest lyskryds er også hurtigst", () => {
  assert.equal(compareText(r(590, 4100, 1), r(600, 4000, 3)),
    `Ruten med færrest lyskryds er også hurtigst: 2${N}lyskryds færre`);
});

test("ingen rute helt uden lyskryds: færrest", () => {
  assert.equal(compareText(r(1500, 20000, 2), r(900, 17900, 6)),
    `Færrest lyskryds: 10${N}min og 2,1${N}km længere, men 4${N}lyskryds færre`);
});
