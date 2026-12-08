import assert from "node:assert/strict";
import { test } from "node:test";
import { routeAnnouncement } from "./route-announcement.ts";

test("ruten annonceres kort med antal lyskryds, tid og distance", () => {
  assert.equal(routeAnnouncement({ lyskryds: 0, tid_s: 720, distance_m: 8500 }),
    "Rute fundet: uden lyskryds, 12\u00a0min, 8,5\u00a0km.");
  assert.equal(routeAnnouncement({ lyskryds: 6, tid_s: 2160, distance_m: 36300 }),
    "Rute fundet: mindst 6\u00a0lyskryds, 36\u00a0min, 36,3\u00a0km.");
});
