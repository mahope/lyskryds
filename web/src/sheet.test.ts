import { test } from "node:test";
import assert from "node:assert/strict";
import { snapSheet, nextSheet, sheetHeights } from "./sheet.ts";

test("bundarket vælger nærmeste af tre højder", () => {
  const heights = sheetHeights(100, 844, 132);
  assert.deepEqual(heights, { collapsed: 100, half: 422, full: 712 });
  assert.equal(snapSheet(150, heights), "collapsed");
  assert.equal(snapSheet(410, heights), "half");
  assert.equal(snapSheet(680, heights), "full");
  assert.equal(snapSheet(999, heights), "full");
});

test("højderne holder sig inden for korte skærme og reserveret kortplads", () => {
  const heights = sheetHeights(100, 300, 180);
  assert.deepEqual(heights, { collapsed: 100, half: 120, full: 120 });
  assert.deepEqual(sheetHeights(100, 180, 132), { collapsed: 100, half: 100, full: 100 });
});

test("knappen kan nå alle tre højder og tilbage igen", () => {
  assert.equal(nextSheet("collapsed"), "half");
  assert.equal(nextSheet("half"), "full");
  assert.equal(nextSheet("full"), "collapsed");
});
