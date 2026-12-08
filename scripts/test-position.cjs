// Browserregression efter pnpm build. Kræver lokalt installeret Playwright.
// Kør fra repoets rod: node scripts/test-position.cjs
const { chromium } = require('playwright');
const { spawn } = require('node:child_process');
const assert = require('node:assert/strict');
const server = spawn('uv', ['run','uvicorn','api.main:app','--port','18725'], {stdio:'inherit'});
(async () => {
  let browser;
  try {
    let ready = false;
    for (let i=0;i<100;i++) {
      try { if ((await fetch('http://localhost:18725/api/health')).ok) { ready = true; break; } } catch {}
      await new Promise(r=>setTimeout(r,200));
    }
    assert.ok(ready, 'Dev-serveren blev ikke klar');
    browser = await chromium.launch({executablePath:process.env.CHROMIUM_EXECUTABLE, chromiumSandbox:true, args:['--use-angle=swiftshader','--enable-unsafe-swiftshader']});
    const context = await browser.newContext({viewport:{width:1280,height:900},geolocation:{latitude:55.396,longitude:10.388}, permissions:['geolocation'],reducedMotion:'reduce'});
    const page = await context.newPage();
    await page.goto('http://localhost:18725/');
    await page.locator('.maplibregl-canvas').waitFor();
    await page.waitForTimeout(3000);
    await page.evaluate(() => {
      const original = navigator.geolocation.getCurrentPosition.bind(navigator.geolocation);
      navigator.geolocation.getCurrentPosition = (...args) => { window.releaseGPS = () => original(...args); };
    });
    await page.locator('#min-position').click();
    await page.locator('[data-pick=til]').click();
    await page.route('**/api/punkt?*', async r=>r.fulfill({response:await r.fetch({url:'http://localhost:18725/api/punkt?p=10.4,55.4'})}));
    await page.locator('.maplibregl-canvas').click({position:{x:850,y:420}});
    await page.waitForFunction(()=>document.querySelector('#til').value !== '');
    await page.unroute('**/api/punkt?*');
    await page.evaluate(()=>window.releaseGPS());
    await page.waitForFunction(()=>!document.querySelector('#min-position').hasAttribute('aria-busy'));
    assert.notEqual(await page.locator('#fra').inputValue(), '', 'GPS skal stadig sætte Fra efter valg af Til');
    await page.locator('.verdict').waitFor();
    await page.locator('#fra').scrollIntoViewIfNeeded();
    await page.waitForTimeout(1500);
    if (process.env.POSITION_SCREENSHOT) await page.screenshot({path:process.env.POSITION_SCREENSHOT});
    console.log('OK: GPS afventer, Til vælges på kortet, Fra sættes og rute beregnes');
    const previousFra = await page.locator('#fra').inputValue();
    await context.setGeolocation({latitude:55.41,longitude:10.42});
    await page.locator('#min-position').click();
    await page.locator('[data-pick=fra]').click();
    await page.evaluate(()=>window.releaseGPS());
    await page.waitForFunction(()=>!document.querySelector('#min-position').hasAttribute('aria-busy'));
    assert.equal(await page.locator('[data-pick=fra]').getAttribute('aria-pressed'),'true');
    assert.equal(await page.locator('#fra').inputValue(), previousFra);
    console.log('OK: valg af Fra forbliver aktivt');
    await page.goto('http://localhost:18725/');
    await page.waitForTimeout(3000);
    await context.setGeolocation({latitude:55.396,longitude:10.388});
    let releaseSnap;
    const snap = new Promise(resolve => { releaseSnap = resolve; });
    let started;
    const snapStarted = new Promise(resolve => { started = resolve; });
    await page.route('**/api/punkt?*', async r => {
      if (r.request().url().includes('10.388000,55.396000')) {
        started();
        await snap;
        await r.continue();
      } else {
        await r.fulfill({response:await r.fetch({url:'http://localhost:18725/api/punkt?p=10.4,55.4'})});
      }
    });
    await page.locator('#min-position').click();
    const timeout = new Promise((_, reject) => {
      const timer = setTimeout(() => reject(new Error('Positionsopslag udeblev')), 10000);
      timer.unref();
    });
    await Promise.race([snapStarted, timeout]);
    await page.locator('[data-pick=til]').click();
    await page.locator('.maplibregl-canvas').click({position:{x:850,y:420}});
    await page.waitForFunction(()=>document.querySelector('[data-pick=til]').getAttribute('aria-pressed')==='false');
    releaseSnap();
    await page.waitForFunction(()=>!document.querySelector('#min-position').hasAttribute('aria-busy'));
    assert.equal(await page.locator('#fra').inputValue(), previousFra);
    await page.locator('.verdict').waitFor();
    console.log('OK: vejpunktopslag afventer, Til vælges på kortet, Fra sættes');
  } finally { await browser?.close(); server.kill(); }
})().catch(e=>{console.error(e);process.exitCode=1;});
