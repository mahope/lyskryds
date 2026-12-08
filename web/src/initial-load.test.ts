import assert from "node:assert/strict";
import { test } from "node:test";
import { mkdtemp, readdir, readFile, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { brotliDecompressSync } from "node:zlib";
import { build } from "vite";

test("bygget forkomprimerer alle JS- og CSS-aktiver, også kortets worker", async () => {
  const outDir = await mkdtemp(join(tmpdir(), "lyskryds-build-"));
  try {
    await build({ logLevel: "silent", build: { outDir } });
    const assets = join(outDir, "assets");
    const files = (await readdir(assets)).filter((name) => /\.(js|css)$/.test(name));
    assert.ok(files.some((name) => name.startsWith("maplibre-gl-worker-")));
    assert.ok(files.some((name) => name.endsWith(".css")));
    for (const name of files) {
      const raw = await readFile(join(assets, name));
      const br = await readFile(join(assets, name + ".br"));
      assert.deepEqual(brotliDecompressSync(br), raw, name);
      assert.ok(br.length < raw.length, name);
    }
  } finally {
    await rm(outDir, { recursive: true });
  }
});
