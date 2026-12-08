import { defineConfig } from "vite";
import { pwa } from "./pwa.mjs";

export default defineConfig({
  plugins: [pwa()],
  build: {
    rolldownOptions: {
      input: { main: "index.html", indsigt: "indsigt.html" },
    },
  },
  server: {
    proxy: {
      "/api": "http://127.0.0.1:8000",
      "/data": "http://127.0.0.1:8000",
    },
  },
});
