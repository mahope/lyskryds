import { test } from "node:test";
import assert from "node:assert/strict";
import { parseMapHash, formatMapHash } from "./map-hash.ts";

test("kortudsnittet bruger rækkefølgen zoom, breddegrad, længdegrad", () => {
  assert.deepEqual(parseMapHash("#10.5/55.4/10.2"), { zoom: 10.5, lat: 55.4, lon: 10.2 });
  assert.equal(formatMapHash({ zoom: 10.5, lat: 55.4, lon: 10.2 }), "#10.5/55.4/10.2");
});

test("ugyldige hashes behandles som et link uden kortudsnit", () => {
  for (const hash of ["", "#andet", "#10//10", "#NaN/55/10", "#10/91/10", "#99/55/10", "#10/55/Infinity"])
    assert.equal(parseMapHash(hash), null, hash);
});

test("eksisterende MapLibre-hashes med kameravinkel bevares", () => {
  const view = { zoom: 10, lat: 55, lon: 10, bearing: 20, pitch: 30 };
  assert.deepEqual(parseMapHash("#10/55/10/20/30"), view);
  assert.equal(formatMapHash(view), "#10/55/10/20/30");
});
