// Read-only smoke first, then environment checks in a fresh browser context.
const { chromium } = require('playwright-core');
const assert = require('node:assert/strict');
const { execFileSync } = require('node:child_process');
const fs = require('node:fs');
const { join } = require('node:path');
const file = process.argv[2];
const report = JSON.parse(fs.readFileSync(file));
const { TICTACTEST_FRONTEND_URL: base, TICTACTEST_CONSOLE_URL: terminal,
  TICTACTEST_BACKEND_VERSION_URL: backend } = process.env;

async function run() {
  const browser = await chromium.launch(process.env.CHROME ? { executablePath: process.env.CHROME } : { channel: 'chrome' });
  const page = await browser.newPage();
  page.setDefaultTimeout(12000);
  const checks = report.checks = {};
  async function check(name, test) {
    checks[name] = 'failed';
    await test();
    checks[name] = 'passed';
    console.log('OK:', name);
  }
  async function get(url, type) {
    const response = await page.request.get(url, { maxRedirects: 0 });
    assert.equal(response.status(), 200);
    assert.ok(response.headers()['content-type'].includes(type));
    return response;
  }
  try {
    await check('Frontend und Konsole', async () => {
      assert.equal(terminal, new URL('/console/', base).href);
      assert.equal(backend, new URL('/backend-version.txt', base).href);
      assert.equal((await page.goto(base)).status(), 200);
      assert.equal(page.url(), base);
      await get(terminal, 'text/html');
      assert.equal(await page.locator('#terminal').evaluate(el => el.src), terminal);
    });
    for (const [component, url] of [['frontend', base + 'version.txt'], ['backend', backend]]) {
      await check(component + ': HTTP und sichtbare Version', async () => {
        const expected = report.versions[component];
        assert.equal((await (await get(url, 'text/plain')).text()).trim(), expected);
        const label = page.locator('#' + component + '-version');
        await label.waitFor({state: 'visible'});
        await page.waitForFunction(id => !document.getElementById(id).textContent.includes('geladen'), component + '-version');
        assert.equal((await label.innerText()).trim(), process.env.NEGATIVE_SMOKE === 'true' && component === 'frontend' ? 'absichtlich-falsch' : expected);
      });
    }
    await check('Runtime-Konfiguration und Assets', async () => {
      const config = await get(base + 'config.js', 'javascript');
      assert.equal(config.headers()['x-tictactest-layout'], 'split-v1');
      assert.match(config.headers()['cache-control'], /no-store/);
      await get(base + 'style.css', 'text/css');
      await get(base + 'app.js', 'javascript');
      assert.equal(await page.locator('#console-link').evaluate(el => el.href), terminal);
      assert.equal(await page.locator('#notice').isVisible(), false);
    });
    await check('WebSocket und Java-Spielstart', async () => {
      await page.frameLocator('#terminal').locator('.xterm').waitFor();
      await page.close();
      execFileSync('python3', [join(__dirname, 'console-smoke.py'), terminal], {timeout: 20000});
    });
    report.status = 'passed';
  } finally {
    fs.writeFileSync(file, JSON.stringify(report, null, 2));
    await browser.close();
  }
}
run().catch(error => {console.error(error); process.exitCode = 1;});
