import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

const origin = "https://lyskryds.mahoje.dk";
for (const [file, path] of [["index.html", "/"], ["indsigt.html", "/indsigt.html"], ["om.html", "/om.html"]]) {
  test(`delingsmetadata i ${file}`, () => {
    const html = readFileSync(new URL(`../${file}`, import.meta.url), "utf8");
    const head = html.match(/<head>([\s\S]*?)<\/head>/)![1];
    const meta = new Map<string, string>();
    for (const tag of head.matchAll(/<meta\b[^>]*>/g)) {
      const attrs = Object.fromEntries([...tag[0].matchAll(/([\w-]+)="([^"]*)"/g)].map(m => [m[1], m[2]]));
      const key = attrs.property ?? attrs.name;
      if (key) {
        assert.ok(!meta.has(key), `Duplikeret metadata: ${key}`);
        meta.set(key, attrs.content);
      }
    }
    assert.ok(meta.get("description")?.trim());
    assert.equal(meta.get("og:title"), head.match(/<title>(.*?)<\/title>/)![1]);
    assert.equal(meta.get("og:description"), meta.get("description"));
    assert.equal(meta.get("og:url"), origin + path);
    assert.equal(meta.get("og:locale"), "da_DK");
    assert.equal(meta.get("og:type"), "website");
    assert.equal(meta.get("og:image"), origin + "/deling.png");
    assert.equal(meta.get("og:image:width"), "1200");
    assert.equal(meta.get("og:image:height"), "630");
    assert.ok(meta.get("og:image:alt")?.trim());
    assert.equal(meta.get("twitter:card"), "summary_large_image");
    for (const key of ["title", "description", "image", "image:alt"])
      assert.equal(meta.get(`twitter:${key}`), meta.get(`og:${key}`));
    assert.match(head, /<link rel="icon" type="image\/svg\+xml" href="\/favicon.svg"/);
    assert.match(head, /<link rel="icon" type="image\/png" href="\/favicon.png"/);
  });
}

test("delingsbillede og favicon har gyldige PNG-mål", () => {
  for (const [name, width, height] of [["deling.png", 1200, 630], ["favicon.png", 32, 32]] as const) {
    const png = readFileSync(new URL(`../public/${name}`, import.meta.url));
    assert.equal(png.subarray(0, 8).toString("hex"), "89504e470d0a1a0a");
    assert.equal(png.readUInt32BE(16), width);
    assert.equal(png.readUInt32BE(20), height);
    assert.ok(png.length < 300_000);
  }
  assert.match(readFileSync(new URL("../public/favicon.svg", import.meta.url), "utf8"), /<svg\b/);
});
