// Kør fra repoets rod efter pnpm build. PLAYWRIGHT_CORE og AXE_CORE kan pege på
// lokalt udpakkede versioner af playwright-core og axe.min.js uden nye projektafhængigheder.
const { chromium } = require(process.env.PLAYWRIGHT_CORE || "playwright-core");
const assert = require("node:assert/strict");
const { spawn } = require("node:child_process");
const fs = require("node:fs");

const phase = process.argv[2] || "efter";
assert.ok(["foer", "efter"].includes(phase));
const port = process.env.AUDIT_PORT || "18735";
const origin = `http://127.0.0.1:${port}`;
const dir = "docs/billeder/nat";
const route = "/?fra=10.388,55.4&til=10.79,55.31&ft=Odense&tt=Nyborg";
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

async function audit() {
  const server = spawn("uv", ["run", "uvicorn", "api.main:app", "--host", "127.0.0.1", "--port", port], {
    stdio: ["ignore", "ignore", "inherit"],
  });
  let browser;
  try {
    for (let i = 0; i < 120; i++) {
      assert.equal(server.exitCode, null, "Dev-serveren stoppede");
      try { if ((await fetch(origin + "/api/health")).ok) break; } catch {}
      await sleep(500);
    }
    browser = await chromium.launch({
      ...(process.env.CHROMIUM_EXECUTABLE ? { executablePath: process.env.CHROMIUM_EXECUTABLE } : {}),
      chromiumSandbox: true,
      args: ["--use-angle=swiftshader", "--enable-unsafe-swiftshader"],
    });
    const page = await browser.newPage({ viewport: { width: 1280, height: 900 }, reducedMotion: "reduce" });
    const report = {};
    fs.mkdirSync(dir, { recursive: true });
    for (const [name, path] of [["forside", "/"], ["rute", route], ["rute-skjult", route], ["indsigt", "/indsigt.html"]]) {
      await page.goto(origin + path);
      if (name === "indsigt") {
        await page.locator("#key:not([aria-busy])").waitFor();
        await page.locator("#frag tbody tr").first().waitFor();
        await page.locator("summary").click();
      } else {
        await page.locator("#jump-list button").first().waitFor();
        if (name.startsWith("rute")) {
          await page.locator(".route-row").first().waitFor({ timeout: 60000 });
          if (name === "rute-skjult") await page.locator(".route-row").last().click();
        } else {
          await page.locator(".maplibregl-ctrl-attrib a").first().waitFor({ state: "attached" });
          await page.locator(".facts summary").click();
        }
      }
      await page.evaluate(() => document.fonts.ready);
      await page.addScriptTag({ path: process.env.AXE_CORE || require.resolve("axe-core/axe.min.js") });
      const result = await page.evaluate(() => axe.run({
        runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"] },
      }));
      report[name] = result.violations.map((v) => ({
        id: v.id, nodes: v.nodes.map((n) => ({ target: n.target, summary: n.failureSummary })),
      }));
      console.log(name, JSON.stringify(report[name]));
      await page.screenshot({ path: `${dir}/35-${phase}-${name}.png`, fullPage: name === "indsigt" });
    }
    fs.writeFileSync(`${dir}/35-axe-${phase}.json`, JSON.stringify(report, null, 2) + "\n");
    if (phase === "foer") return;
    for (const [name, findings] of Object.entries(report)) assert.equal(findings.length, 0, name);

    await page.goto(origin + "/");
    await page.locator("#jump-list button").first().waitFor();
    await page.keyboard.press("Tab");
    assert.equal(await page.evaluate(() => document.activeElement.className), "skip-link");
    await page.keyboard.press("Enter");
    assert.equal(await page.evaluate(() => document.activeElement.id), "panel");
    await page.keyboard.press("Tab");
    assert.equal(await page.evaluate(() => document.activeElement.id), "fra");
    assert.equal(await page.locator("#fra").evaluate((e) => getComputedStyle(e).outlineStyle), "solid");
    console.log("Springlink og tastaturfokus: OK");

    await page.goto(origin + route);
    await page.locator(".route-row").first().waitFor({ timeout: 60000 });
    assert.match(await page.locator("#route-status").textContent(), /^Rute fundet: mindst 6/);
    assert.equal(await page.locator("#result").getAttribute("aria-live"), null);
    assert.equal(await page.locator("#go .spinner").evaluate((e) => getComputedStyle(e).animationName), "none");
    await page.locator(".route-row").last().click();
    assert.equal(await page.locator(".route-row").last().getAttribute("aria-pressed"), "false");
    console.log("Rutestatus, reduceret bevægelse og vis/skjul: OK");

    for (const [width, scale] of [[1280, 2], [320, 1], [320, 2]]) {
      await page.setViewportSize({ width, height: 900 });
      await page.evaluate((scale) => document.documentElement.style.fontSize = (scale * 100) + "%", scale);
      await page.locator(".route-row").first().scrollIntoViewIfNeeded();
      const sizes = await page.evaluate(() => {
        const panel = document.querySelector("#panel");
        return {
          panel: [panel.clientWidth, panel.scrollWidth],
          overflow: [...panel.querySelectorAll("button, .verdict, .r-stats, .masthead, .panel-body")]
            .filter((e) => e.clientWidth && e.scrollWidth > e.clientWidth + 2)
            .map((e) => [e.className, e.clientWidth, e.scrollWidth]),
        };
      });
      console.log("Tekstforstørrelse", width, scale, JSON.stringify(sizes));
      assert.ok(sizes.panel[1] <= sizes.panel[0] + 1);
      assert.deepEqual(sizes.overflow, []);
      if (width === 320 && scale === 2) await page.screenshot({ path: `${dir}/35-efter-tekst200.png` });
    }
    await page.goto(origin + "/indsigt.html");
    await page.locator("#frag tbody tr").first().waitFor();
    await page.evaluate(() => document.documentElement.style.fontSize = "200%");
    await page.locator("summary").click();
    const overflow = await page.evaluate(() => [document.documentElement.scrollWidth, document.documentElement.clientWidth]);
    assert.equal(overflow[0], overflow[1]);
    console.log("Indsigt, 200 % tekst og 320 px bredde:", overflow);
    const row = page.locator("#alle tbody tr").filter({ has: page.getByRole("rowheader", { name: "5762 Vester Skerninge", exact: true }) });
    await row.waitFor();
    const cells = row.locator("td");
    assert.equal(await cells.count(), 5);
    for (const [i, cell] of (await cells.all()).entries()) {
      const visible = await cell.evaluate((e) => {
        e.scrollIntoView({ block: "center", inline: "center" });
        const range = document.createRange();
        range.selectNodeContents(e);
        const text = range.getBoundingClientRect();
        const wrap = e.closest(".table-wrap").getBoundingClientRect();
        const y = (text.top + text.bottom) / 2;
        return text.left >= wrap.left && text.right <= wrap.right &&
          [text.left + 1, (text.left + text.right) / 2, text.right - 1]
            .every((x) => e.contains(document.elementFromPoint(x, y)));
      });
      if (i === 0) await page.screenshot({ path: `${dir}/35-efter-indsigt-tekst200.png` });
      assert.ok(visible, `Statistik for 5762 Vester Skerninge kan ikke læses: ${await cell.textContent()}`);
    }
    console.log("Indsigt, alle statistikceller for 5762 Vester Skerninge er synlige efter rulning: OK");
  } finally {
    await browser?.close();
    server.kill("SIGTERM");
  }
}

audit().catch((e) => { console.error(e); process.exitCode = 1; });
