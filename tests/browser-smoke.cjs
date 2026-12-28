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
  const server = `
import socket, uvicorn
from dataclasses import replace
from communicore import config
from communicore.api import ROOT, create_app
with socket.socket() as sock:
    sock.bind(("127.0.0.1", 0))
    settings = replace(config.load(ROOT / "config.example.toml"), port=sock.getsockname()[1])
    app = create_app(settings, ROOT, demo=True)
    print(settings.port, flush=True)
    uvicorn.Server(uvicorn.Config(app, log_level="warning")).run(sockets=[sock])
`;
  const daemon = spawn(python, ['-u', '-c', server],
    { cwd: root, stdio: ['ignore', 'pipe', 'inherit'], windowsHide: true });
  let browser;
  try {
    const lines = require('node:readline').createInterface({ input: daemon.stdout });
    const port = (await lines[Symbol.asyncIterator]().next()).value;
    assert(Number(port) > 0, 'Replay did not start');
    const url = 'http://127.0.0.1:' + port;
    let ready = false;
    for (let i = 0; i < 120; i++) {
      if (daemon.exitCode !== null) throw Error('Replay exited.');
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
    const picker = page.locator('cc-roster-picker').getByRole('combobox', { name: 'Roster', exact: true });
    assert.equal(await picker.inputValue(), 'classic');
    let sheetRequests = 0;
    page.on('request', request => {
      if (request.url().includes('/art/pavilion.svg')) sheetRequests++;
    });
    await picker.selectOption('pavilion');
    await page.locator('article').filter({hasText: 'Skipper'}).waitFor();
    await page.locator('article img').evaluateAll(images => Promise.all(images.map(i => i.decode())));
    await page.evaluate(async () => {
      await document.fonts.ready;
      for (const name of ['Audiowide', 'Space Grotesk', 'IBM Plex Mono']) {
        const loaded = await document.fonts.load('400 16px "' + name + '"');
        if (!loaded.length) throw Error('Missing bundled font: ' + name);
      }
    });
    await pause(700);
    assert.equal(sheetRequests, 1, 'All portraits should share one transfer');
    if (process.env.COMMONS_SCREENSHOT) await page.screenshot({ path: process.env.COMMONS_SCREENSHOT, fullPage: true });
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
    await page.setViewportSize({width: 390, height: 844});
    assert(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth));
    await picker.selectOption('classic');
    await page.locator('article').filter({hasText: 'Mira Sol'}).waitFor();
    await page.setViewportSize({width: 1280, height: 900});
    await page.locator('.project-add input').fill(path.join(root, 'tests'));
    await page.locator('.project-add select').selectOption('pavilion');
    await page.getByRole('button', { name: 'Add project' }).click();
    await page.waitForFunction(() => document.querySelectorAll('article').length === 16);
    const added = page.locator('.project-row').filter({hasText: 'tests'});
    await added.locator('.project-focus').click();
    await page.locator('article').filter({hasText: 'Skipper'}).waitFor();
    assert.equal(await cards.count(), 8);
    await added.locator('select').selectOption('basil');
    await page.locator('article').filter({hasText: 'Iris'}).waitFor();
    await page.locator('article img').evaluateAll(images => Promise.all(images.map(i => i.decode())));
    await added.locator('select').selectOption('classic');
    await page.locator('article').filter({hasText: 'Mira Sol'}).waitFor();
    page.once('dialog', dialog => dialog.accept());
    await added.locator('.remove-project').click();
    await added.waitFor({state: 'detached'});
    assert.equal(await cards.count(), 8);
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
