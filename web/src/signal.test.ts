import assert from "node:assert/strict";
import { test } from "node:test";
import { signalDetails } from "./signal.ts";

test("linket bruger lyskrydsets koordinater, når data kun har antal signaler", () => {
  assert.deepEqual(signalDetails(10.359847, 55.365835, { n: 4 }), {
    href: "https://www.openstreetmap.org/?mlat=55.365835&mlon=10.359847#map=19/55.365835/10.359847",
    count: "4 signalnoder i klyngen.",
  });
});

test("én signalnode og manglende antal", () => {
  assert.equal(signalDetails(10, 55, { n: 1 }).count, "1 signalnode i klyngen.");
  assert.equal(signalDetails(10, 55, {}).count, "");
});
