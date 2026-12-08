// Kør fra repoet efter uv sync og pnpm build, med Playwright i Node's modulsti.
// NODE_PATH=/sti/til/node_modules node scripts/maal-frontend.cjs [skærmbillede.png]
const { chromium } = require("playwright");
const { spawn } = require("node:child_process");
const { createServer } = require("node:net");
const { get } = require("node:http");
const { join } = require("node:path");

const root = join(__dirname, "..");
const pause = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
const median = (values) => [...values].sort((a, b) => a - b)[Math.floor(values.length / 2)];

// Node's fetch pakker kodningen ud; http.get tæller de faktiske bytes på forbindelsen.
function transfer(url, encoding) {
  return new Promise((resolve, reject) => {
    get(url, { headers: { "Accept-Encoding": encoding } }, (response) => {
      let bytes = 0;
      response.on("data", (chunk) => { bytes += chunk.length; });
      response.on("end", () => {
        if (response.statusCode !== 200) reject(new Error(`HTTP ${response.statusCode}: ${url}`));
        else resolve(bytes);
      });
      response.on("error", reject);
    }).on("error", reject);
  });
}

async function main() {
  const socket = createServer();
  await new Promise((resolve) => socket.listen(0, "127.0.0.1", resolve));
  const port = socket.address().port;
  await new Promise((resolve) => socket.close(resolve));
  const url = `http://127.0.0.1:${port}`;
  const server = spawn(join(root, ".venv/bin/uvicorn"), [
    "api.main:app", "--host", "127.0.0.1", "--port", String(port), "--log-level", "warning",
  ], { cwd: root, stdio: "inherit", env: {
    ...process.env, DATA_DIR: join(root, "data/fyn"), STATIC_DIR: join(root, "web/dist"), WARM_TILES: "0",
  } });
  let browser;
  const samples = [];
  const scripts = new Set();
  try {
    let ready = false;
    for (let i = 0; i < 120 && !ready; i++) {
      try { ready = (await fetch(url + "/api/health")).ok; } catch {}
      if (!ready) await pause(250);
    }
    if (!ready) throw new Error("Den lokale server meldte ikke klar");
    browser = await chromium.launch({
      headless: true, chromiumSandbox: true,
      args: ["--use-angle=swiftshader", "--enable-unsafe-swiftshader"],
    });
    for (let i = 0; i < 3; i++) {
      const context = await browser.newContext({
        viewport: { width: 390, height: 844 }, deviceScaleFactor: 1, isMobile: true, hasTouch: true,
      });
      const page = await context.newPage();
      const cdp = await context.newCDPSession(page);
      await cdp.send("Network.enable");
      await cdp.send("Network.setCacheDisabled", { cacheDisabled: true });
      await cdp.send("Network.emulateNetworkConditions", {
        offline: false, latency: 150, downloadThroughput: 1_600_000 / 8, uploadThroughput: 750_000 / 8,
      });
      await cdp.send("Emulation.setCPUThrottlingRate", { rate: 4 });
      await page.addInitScript(() => {
        window.lcp = null;
        new PerformanceObserver((list) => {
          window.lcp = list.getEntries().at(-1).startTime;
        }).observe({ type: "largest-contentful-paint", buffered: true });
      });
      page.on("response", (response) => {
        if (response.url().startsWith(url + "/assets/") && response.url().endsWith(".js")) {
          scripts.add(response.url());
          console.log(response.url().split("/").at(-1), response.headers()["content-encoding"]);
        }
      });
      page.on("pageerror", (error) => console.error(error.message));
      await page.goto(url, { waitUntil: "domcontentloaded", timeout: 60_000 });
      await page.waitForFunction(() => performance.getEntriesByName("kort-klar").length, {}, { timeout: 60_000 });
      // Giv appens ø- og signaldata tid til at tegne før skærmbilledet.
      await pause(3000);
      const sample = await page.evaluate(() => ({
        lcp: window.lcp, kort: performance.getEntriesByName("kort-klar")[0].startTime,
      }));
      if (sample.lcp === null) throw new Error("LCP-målingen mangler");
      samples.push(sample);
      console.log(sample);
      if (i === 0 && process.argv[2]) await page.screenshot({ path: process.argv[2] });
      await context.close();
    }
    const size = async (encoding) => (await Promise.all([...scripts].map((script) =>
      transfer(script, encoding)))).reduce((sum, bytes) => sum + bytes, 0);
    console.log({
      lcpMs: median(samples.map((s) => s.lcp)),
      kortMs: median(samples.map((s) => s.kort)),
      jsGzipBytes: await size("gzip"),
      jsOverfoertBytes: await size("br, gzip"),
    });
  } finally {
    await browser?.close();
    server.kill("SIGTERM");
  }
}

main().catch((err) => { console.error(err); process.exitCode = 1; });
