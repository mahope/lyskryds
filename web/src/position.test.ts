import assert from "node:assert/strict";
import { test } from "node:test";
import { currentPosition, roadPoint } from "./position.ts";

test("position bruger længdegrad før breddegrad", async () => {
  const geo = { getCurrentPosition: (ok: PositionCallback) => ok({ coords: { longitude: 10.388, latitude: 55.396 } } as GeolocationPosition) };
  assert.deepEqual(await currentPosition(geo), [10.388, 55.396]);
});

test("afvist tilladelse og manglende position giver forskellige fejl", async () => {
  for (const code of [1, 2, 3]) {
    const geo = { getCurrentPosition: (_ok: PositionCallback, fail: PositionErrorCallback) => fail({ code } as GeolocationPositionError) };
    await assert.rejects(currentPosition(geo), code === 1 ? /tilladelse/ : /finde din position/);
  }
  await assert.rejects(currentPosition(undefined), /finde din position/);
});

test("vejpunkt bruger API'ets koordinater og adresse", async () => {
  const pt = { lon: 10.389, lat: 55.397, tekst: "Vestergade" };
  const request = async (url: string) => {
    assert.equal(url, "/api/punkt?p=10.388000,55.396000");
    return Response.json(pt);
  };
  assert.deepEqual(await roadPoint(10.388, 55.396, request), pt);
});

test("vejpunkt skelner mellem 422 og serverfejl", async () => {
  assert.equal(await roadPoint(0, 0, async () => new Response(null, { status: 422 })), null);
  await assert.rejects(roadPoint(0, 0, async () => new Response(null, { status: 503 })));
});
