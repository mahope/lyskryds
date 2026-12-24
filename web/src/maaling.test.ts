import assert from "node:assert/strict";
import { mkdtempSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { after, before, test } from "node:test";
import { runInNewContext } from "node:vm";
import { build } from "vite";
import { workerSource } from "../pwa.mjs";

const origin = "https://lyskryds.mahoje.dk";
const shared = "/?fra=10.79,55.31&til=9.73,55.5&ft=Torvet+1%2C+Nyborg&tt=%C3%98stergade+1&undgaa=motorvej#12/55.3/10.8";
const secrets = /fra|til|ft=|tt=|undgaa|motorvej|Torvet|Nyborg|stergade|55\.|10\.|9\.73|#|%/;

// Hvert kald svarer til én sideindlæsning.
function load(title = "Sidens titel") {
  const window: Record<string, any> = {};
  const document = { title };
  runInNewContext(readFileSync(new URL("../public/maaling.js", import.meta.url), "utf8"),
    { window, document, location: { origin }, URL, URLSearchParams });
  return { window, document, send: (payload: any, type = "event") => window.umamiBeforeSend(type, payload) };
}
const view = (url: string, extra = {}) => ({
  website: "id", hostname: "lyskryds.mahoje.dk", language: "da", screen: "390x844",
  title: "Sidens titel", url: origin + url, referrer: "", ...extra,
});

test("en delt rute sendes kun som stien", () => {
  const sent = load().send(view(shared, { referrer: shared }));
  assert.equal(sent.url, "/");
  assert.equal(sent.referrer, "/");
  assert.doesNotMatch(JSON.stringify(sent), secrets);
});

test("kendte kampagnefelter beholdes, alt andet fjernes", () => {
  assert.equal(load().send(view("/om.html?ref=mahoje.dk&x=1&utm_term=Nyborg&utm_source=linked-in&utm_medium=social&utm_campaign=jul_26#a")).url,
    "/om.html?utm_source=linked-in&utm_medium=social&utm_campaign=jul_26&ref=mahoje.dk");
});

test("adresser og andre ugyldige værdier i kampagnefelter fjernes", () => {
  for (const value of ["Torvet 1, Nyborg", "Østergade", "10.79,55.31", "a@b.dk", "", "a".repeat(41), "ok\nTorvet"]) {
    for (const key of ["utm_source", "utm_medium", "utm_campaign", "ref"])
      assert.equal(load().send(view(`/?${key}=${encodeURIComponent(value)}`)).url, "/", `${key}=${value}`);
  }
  assert.equal(load().send(view(`/?ref=${"a".repeat(40)}`)).url, `/?ref=${"a".repeat(40)}`);
});

test("henvisningen skæres til origin og sti, og egne sider til stien", () => {
  for (const [referrer, expected] of [
    ["https://eksempel.dk/side?q=Torvet+1#x", "https://eksempel.dk/side"],
    [origin + shared, "/"],
    ["/indsigt.html?x=1", "/indsigt.html"],
    ["android-app://dk.eksempel/x", ""],
    ["https://", ""],
    ["", ""],
    [undefined, ""],
  ]) assert.equal(load().send(view("/", { referrer })).referrer, expected, referrer);
});

test("titlen er den faste fra indlæsningen, og ukendte felter sendes ikke", () => {
  const page = load("Lyskryds");
  page.document.title = "Torvet 1, Nyborg";
  const sent = page.send(view("/", { title: "Torvet 1, Nyborg", id: "bruger", data: { fra: "Torvet 1" } }));
  assert.deepEqual({ ...sent }, { website: "id", hostname: "lyskryds.mahoje.dk", language: "da",
    screen: "390x844", title: "Lyskryds", url: "/", referrer: "" });
});

test("replaceState under brug giver ikke nye sidevisninger, heller ikke når utm forsvinder", () => {
  const { send } = load();
  assert.equal(send(view("/?utm_source=linkedin")).url, "/?utm_source=linkedin");
  for (const url of ["/", shared, "/?utm_source=linkedin"]) assert.equal(send(view(url)), false, url);
});

test("hændelser, andre typer og ugyldige eller fremmede adresser sendes ikke", () => {
  const { send } = load();
  assert.equal(send(view("/", { name: "klik" })), false);
  for (const type of ["identify", "performance", "error"]) assert.equal(send(view("/"), type), false);
  for (const url of ["https://", "", undefined, "https://eksempel.dk/", "data:text/html,x"])
    assert.equal(send({ ...view("/"), url }), false, url);
  assert.equal(send(undefined), false);
  assert.equal(send(view("/")).url, "/"); // en afvist besked bruger ikke sidevisningen
});

test("service workeren lader statistikserveren være", () => {
  const handlers = new Map();
  runInNewContext(workerSource("x", ["/index.html", "/s.js"]), {
    self: { location: { origin }, addEventListener: (name: string, fn: unknown) => handlers.set(name, fn) }, URL,
  });
  for (const [method, path] of [["GET", "/s.js"], ["POST", "/api/c"]])
    handlers.get("fetch")({ request: { url: "https://stats.mahoje.dk" + path, method, mode: "cors" },
      respondWith: () => assert.fail("Må ikke opfanges") });
});

let dist: string;
before(async () => {
  dist = mkdtempSync(join(tmpdir(), "lyskryds-maaling-"));
  await build({ logLevel: "silent", build: { outDir: dist } });
});
after(() => rmSync(dist, { recursive: true }));

for (const file of ["index.html", "indsigt.html", "om.html"]) {
  test(`bygget ${file} indlæser vasken før trackeren`, () => {
    const head = readFileSync(join(dist, file), "utf8").match(/<head>([\s\S]*?)<\/head>/)![1];
    const local = head.indexOf('<script src="/maaling.js"></script>');
    const tracker = head.match(/<script[^>]*src="https:\/\/stats\.mahoje\.dk\/s\.js"[^>]*>/g) ?? [];
    assert.equal(tracker.length, 1);
    assert.ok(local > head.indexOf("<title>") && local < head.indexOf(tracker[0]));
    assert.match(tracker[0], /\basync\b/);
    assert.match(tracker[0], /data-domains="lyskryds\.mahoje\.dk"/);
    assert.match(tracker[0], /data-before-send="umamiBeforeSend"/);
    // Id'et kommer kun fra maaling.js: uden vasken kan trackeren ikke sende noget.
    assert.doesNotMatch(head, /website-id/);
  });
}

test("website-id'et sættes sammen med vasken, og service workeren cacher ikke målingen", () => {
  assert.equal(load().window.umamiConfig.websiteId, "736259e2-8bf9-42fe-b1ea-888d4701115d");
  assert.doesNotMatch(readFileSync(join(dist, "sw.js"), "utf8"), /stats\.mahoje\.dk|maaling\.js/);
});
