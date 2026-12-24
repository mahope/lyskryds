import { brotliCompressSync, constants } from "node:zlib";
import { defineConfig, type Plugin } from "vite";
import { maaling } from "./maaling.mjs";
import { pwa } from "./pwa.mjs";

// Aktiverne har hash i filnavnet og ændres aldrig. Komprimér én gang ved build.
function compressedAssets(): Plugin {
  return {
    name: "forkomprimer-aktiver",
    apply: "build",
    generateBundle: {
      order: "post",
      handler(_options, bundle) {
        for (const [name, asset] of Object.entries(bundle)) {
          if (!name.startsWith("assets/") || !/\.(js|css)$/.test(name)) continue;
          const raw = Buffer.from(asset.type === "chunk" ? asset.code : asset.source);
          this.emitFile({ type: "asset", fileName: name + ".br", source: brotliCompressSync(raw, {
            params: { [constants.BROTLI_PARAM_QUALITY]: 11 },
          }) });
        }
      },
    },
  };
}

export default defineConfig({
  plugins: [compressedAssets(), maaling(), pwa()],
  build: {
    rolldownOptions: {
      input: { main: "index.html", indsigt: "indsigt.html", om: "om.html" },
    },
  },
  server: {
    proxy: {
      "/api": "http://127.0.0.1:8000",
      "/data": "http://127.0.0.1:8000",
    },
  },
});
