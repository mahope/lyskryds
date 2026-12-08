import assert from "node:assert/strict";
import { test } from "node:test";
import { latToY, lonToX, tileZoomFor, tilesFor } from "./tiles.ts";

test("niveau efter zoom", () => {
  assert.equal(tileZoomFor(6), null);
  assert.equal(tileZoomFor(7.99), null);
  assert.equal(tileZoomFor(8), 9);
  assert.equal(tileZoomFor(9.99), 9);
  assert.equal(tileZoomFor(10), 10);
  assert.equal(tileZoomFor(11), 10);
  assert.equal(tileZoomFor(11.99), 10);
  assert.equal(tileZoomFor(12), 11);
  assert.equal(tileZoomFor(17), 11);
});

test("niveauer fra serveren", () => {
  const lv: [number, number | null][] = [[0, null], [10, 10], [12, 11]];
  assert.equal(tileZoomFor(9, lv), null);
  assert.equal(tileZoomFor(10.5, lv), 10);
  assert.equal(tileZoomFor(13, lv), 11);
});

test("flise-koordinater som på serveren (Odense)", () => {
  // api/tiles.py: tile_of(10.388, 55.396, 11) = (1083, 643)
  assert.equal(lonToX(10.388, 11), 1083);
  assert.equal(latToY(55.396, 11), 643);
});

test("udsnit giver de dækkede fliser, kun dem der findes", () => {
  const existing = new Set(["11/1083/643", "11/1084/643", "11/1082/642", "11/1090/650", "9/270/160"]);
  // 10.38-10.56 dækker x 1083-1084 (grænsen ligger ved 10.547), 55.39-55.40 kun y 643
  const got = tilesFor({ west: 10.38, south: 55.39, east: 10.56, north: 55.40 }, 11, existing);
  assert.deepEqual(got.sort(), ["11/1083/643", "11/1084/643"]);
});
