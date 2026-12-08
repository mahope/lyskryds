import assert from "node:assert/strict";
import { test } from "node:test";
import { shareRoute } from "./share.ts";

const data = {
  title: "Rute uden lyskryds: Torvet 1 → Østergade 1",
  url: "https://lyskryds.mahoje.dk/?fra=1,2&til=3,4&undgaa=motorvej",
};

test("bruger native deling frem for udklipsholderen", async () => {
  let shared: ShareData | undefined;
  const result = await shareRoute({
    share: async (value) => { shared = value; },
    clipboard: { writeText: async () => assert.fail("Må ikke kopiere") },
  }, data);
  assert.equal(result, "shared");
  assert.deepEqual(shared, data);
});

test("kopierer hele linket, når deling ikke findes", async () => {
  let copied = "";
  assert.equal(await shareRoute({
    clipboard: { writeText: async (value) => { copied = value; } },
  }, data), "copied");
  assert.equal(copied, data.url);
});

test("annulleret deling kopierer ikke noget", async () => {
  assert.equal(await shareRoute({
    share: async () => { throw new DOMException("Annulleret", "AbortError"); },
    clipboard: { writeText: async () => assert.fail("Må ikke kopiere") },
  }, data), "cancelled");
});

test("mislykket deling forsøger at kopiere linket", async () => {
  let copied = "";
  assert.equal(await shareRoute({
    share: async () => { throw new Error("Ikke understøttet"); },
    clipboard: { writeText: async (value) => { copied = value; } },
  }, data), "copied");
  assert.equal(copied, data.url);
});

test("tilbyder manuel kopiering, når udklipsholderen afviser", async () => {
  assert.equal(await shareRoute({
    clipboard: { writeText: async () => { throw new Error("Afvist"); } },
  }, data), "manual");
});

test("tilbyder manuel kopiering uden delings- eller kopierings-API", async () => {
  assert.equal(await shareRoute({}, data), "manual");
});
