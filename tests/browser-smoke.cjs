// Run after npm ci and npm run build in frontend. Starts its own isolated replay.
const { chromium } = require('../frontend/node_modules/@playwright/test');
const { default: AxeBuilder } = require('../frontend/node_modules/@axe-core/playwright');
const { spawn } = require('node:child_process');
const { once } = require('node:events');
const assert = require('node:assert/strict');
const path = require('node:path');
const root = path.resolve(__dirname, '..');
const python = path.join(root, '.venv', process.platform === 'win32' ? 'Scripts/python.exe' : 'bin/python');
const pause = ms => new Promise(resolve => setTimeout(resolve, ms));

async function check() {
  const daemon = spawn(python, ['-u', '-m', 'communicore', 'replay', '--no-build', '--config', 'config.example.toml'],
    { cwd: root, stdio: ['ignore', 'inherit', 'inherit'], windowsHide: true });
  const url = 'http://127.0.0.1:4747';
  let browser;
  try {
    let ready = false;
    for (let i = 0; i < 120; i++) {
      if (daemon.exitCode !== null) throw Error('Replay exited. Check port 4747.');
      const response = await fetch(url + '/api/config').catch(() => null);
      if (response?.ok && (await response.json()).replay) { ready = true; break; }
      await pause(250);
    }
    assert(ready, 'Daemon readiness timed out');
    browser = await chromium.launch();
    const context = await browser.newContext({ viewport: { width: 1280, height: 900 } });
    const page = await context.newPage();
    const errors = [];
    page.on('pageerror', error => errors.push(error.message));
    await page.goto(url, { waitUntil: 'domcontentloaded' });
    await page.waitForSelector('article', { timeout: 10000 });
    await pause(1800);
    const cards = page.locator('article');
    console.log((await page.locator('main').innerText()).slice(0, 510));
    assert.equal(await cards.count(), 8);
    assert.equal(await page.locator('article img').evaluateAll(imgs => imgs.filter(i => i.naturalWidth > 0).length), 8);
    if (process.env.COMMONS_SCREENSHOT) await page.screenshot({ path: process.env.COMMONS_SCREENSHOT });
    const audit = async () => {
      const result = await new AxeBuilder({ page }).withTags(['wcag2a','wcag2aa','wcag21aa']).analyze();
      return result.violations.map(v => [v.id, v.nodes[0].target, v.nodes[0].failureSummary]);
    };
    const failures = await audit();
    const button = cards.first().getByRole('button').first();
    await button.focus();
    await page.keyboard.press('Enter');
    await page.getByRole('dialog').waitFor({timeout: 3000});
    failures.push(...await audit());
    await page.keyboard.press('Escape');
    await page.getByRole('dialog').waitFor({state: 'hidden',timeout: 3000});
    assert(await button.evaluate(b => b === document.activeElement));
    assert.deepEqual(errors, []);
    assert.deepEqual(failures, []);
    console.log('Live replay, portraits, keyboard and axe checks passed.');
  } finally {
    await browser?.close();
    if (daemon.exitCode === null) {
      const done = once(daemon, 'exit');
      daemon.kill();
      await done;
    }
  }
}
check().catch(error => { console.error(error); process.exitCode = 1; });
