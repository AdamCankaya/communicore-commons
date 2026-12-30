// Run after npm ci and npm run build in frontend. Starts its own isolated demo.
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
    assert(Number(port) > 0, 'Demo Mode did not start');
    const url = 'http://127.0.0.1:' + port;
    let ready = false;
    for (let i = 0; i < 120; i++) {
      if (daemon.exitCode !== null) throw Error('Demo Mode exited.');
      const response = await fetch(url + '/api/config').catch(() => null);
      if (response?.ok && (await response.json()).replay) { ready = true; break; }
      await pause(250);
    }
    assert(ready, 'Daemon readiness timed out');
    browser = await chromium.launch({ channel: process.env.PW_CHANNEL || undefined });
    const context = await browser.newContext({ viewport: { width: 1280, height: 900 } });
    const page = await context.newPage();
    const errors = [];
    page.on('pageerror', error => errors.push(error.message));
    await page.goto(url, { waitUntil: 'domcontentloaded' });
    await page.waitForSelector('article', { timeout: 10000 });
    await page.getByText('Demo Mode · Simulated activity').waitFor();
    assert.equal(await page.getByRole('button', { name: 'Connect My Agents' }).count(), 1);
    await page.getByRole('button', { name: 'Connect My Agents' }).click();
    await page.getByText(/Stop Demo Mode from the terminal/).waitFor();
    await page.getByRole('button', { name: 'Close connection instructions' }).click();
    await pause(1800);
    const cards = page.locator('article');
    console.log((await page.locator('main').innerText()).slice(0, 510));
    assert.equal(await cards.count(), 8);
    assert.equal(await page.locator('article img').evaluateAll(imgs => imgs.filter(i => i.naturalWidth > 0).length), 8);
    const audit = async () => {
      const result = await new AxeBuilder({ page }).withTags(['wcag2a','wcag2aa','wcag21aa']).analyze();
      return result.violations.map(v => [v.id, v.nodes[0].target, v.nodes[0].failureSummary]);
    };
    const failures = await audit();
    const libraryButton = page.getByRole('button', {name: 'Character Library', exact:true});
    await libraryButton.click();
    const library = page.locator('cc-character-library');
    await library.getByRole('dialog').waitFor();
    await library.getByText('Sprout',{exact:true}).first().waitFor({timeout:5000});
    await library.locator('img').evaluateAll(images => Promise.all(images.map(i => i.decode())));
    assert.equal(await library.locator('img').count() >= 24, true);
    failures.push(...await audit());
    await library.getByRole('button', {name: /New character/}).click();
    const editor = library.locator('.animation-editor');
    const selector = editor.getByLabel('Animation preset');
    const preview = editor.locator('app-animated-avatar');
    const states = editor.locator('.preview-controls button');
    const animationNames = () => preview.evaluate(el =>
      el.getAnimations({subtree: true}).map(animation => animation.animationName));
    await preview.locator('img').evaluate(image => image.decode());
    failures.push(...await audit());
    for (const id of ['classic', 'energetic', 'calm', 'robotic', 'botanical', 'cosmic', 'static']) {
      await selector.selectOption(id);
      await preview.locator('.preset-' + id).waitFor({ timeout: 3000 });
      for (const [index, status] of ['idle', 'thinking', 'tool', 'done', 'error'].entries()) {
        await states.nth(index).click();
        await preview.locator('.status-orbit.' + status).waitFor({timeout: 3000});
        if (status === 'done') await editor.getByRole('button', {name: 'Replay'}).click();
        const names = await animationNames();
        assert.equal(names.length > 0, id !== 'static', id + ' ' + status + ' ' + names);
        if (process.env.PRESET_SCREENSHOTS && ['tool', 'done'].includes(status)) {
          await pause(150);
          await editor.screenshot({path: process.env.PRESET_SCREENSHOTS + '-' + id + '-' + status + '.png'});
        }
      }
    }
    await page.setViewportSize({width: 1280, height: 1350});
    await selector.selectOption('botanical');
    await editor.locator('.customize-toggle').press('Enter');
    const panel = editor.locator('.state-customizations');
    await panel.waitFor({timeout: 3000});
    const choices = panel.locator('select');
    assert.equal(await choices.count(), 5);
    failures.push(...await audit());
    const screenshot = async suffix => {
      if (process.env.PRESET_SCREENSHOTS) {
        await editor.screenshot({path: process.env.PRESET_SCREENSHOTS + '-' + suffix + '.png'});
      }
    };
    // Exercise every compatible option against actual browser keyframes.
    const properties = require('../schemas/agents.roster.schema.json').items.properties.animation.properties.overrides.properties;
    for (const [index, state] of Object.keys(properties).entries()) {
      const choice = choices.nth(index);
      const ids = await choice.locator('option').evaluateAll(opts => opts.map(o => o.value));
      assert.deepEqual(ids.sort(), ['inherit', ...properties[state].enum].sort());
      await states.nth(index).click();
      for (const id of properties[state].enum) {
        await choice.selectOption(id);
        await preview.locator('.fx-' + id).waitFor({timeout: 2500});
        const animations = await animationNames();
        assert.equal(animations.length > 0, id !== 'none', state + ' / ' + id);
      }
      await choice.selectOption('inherit');
    }
    await choices.nth(3).selectOption('star-burst');
    await selector.selectOption('cosmic');
    assert.equal(await choices.nth(3).inputValue(), 'star-burst');
    await selector.selectOption('botanical');
    await editor.getByRole('button', {name:'Play lifecycle'}).click();
    const waitState = status => preview.locator('.status-orbit.' + status).waitFor({timeout: 4500});
    await waitState('thinking');
    await editor.getByRole('button', {name:'Pause preview'}).click();
    await page.waitForFunction(el => {
      const anims = el.getAnimations({subtree:true});
      return anims.length > 0 && anims.every(a => a.playState === 'paused');
    }, await preview.elementHandle(), {timeout: 1500});
    await editor.getByRole('button', {name:'Resume preview'}).click();
    for (const state of ['tool', 'thinking', 'done']) await waitState(state);
    await pause(200);
    await screenshot('sequence');
    await waitState('idle');
    await editor.getByRole('button', {name:'Play error scenario'}).click();
    for (const state of ['thinking','tool','error']) await waitState(state);
    await pause(280);
    await screenshot('fold');
    await waitState('idle');
    await editor.getByRole('button', {name:'Reset all overrides'}).click();
    await states.nth(3).click();
    await pause(300);
    await screenshot('bloom');
    await page.emulateMedia({reducedMotion: 'reduce'});
    await selector.selectOption('cosmic');
    await states.nth(2).click();
    assert.deepEqual(await animationNames(), []);
    await page.setViewportSize({width: 390, height: 844});
    assert(await editor.evaluate(el => el.scrollWidth <= el.clientWidth));
    if (process.env.PRESET_SCREENSHOTS) await editor.screenshot({path: process.env.PRESET_SCREENSHOTS + '-mobile.png'});
    await page.setViewportSize({width: 1280, height: 900});
    await page.emulateMedia({reducedMotion: 'no-preference'});
    await library.locator('.edit-form').getByRole('button', {name: 'Cancel'}).click();
    await library.getByRole('button',{name:/^Teams/}).first().click();
    await library.getByText('BASIL',{exact:true}).first().waitFor({timeout:5000});
    await library.locator('.team-summary').filter({hasText:'BASIL'}).click();
    await library.getByRole('button',{name:/Duplicate to customize/}).click();
    await library.locator('.team-new-form').waitFor({timeout:5000});
    assert.equal(await library.locator('.team-new-form .team-pick.active').count(), 8);
    failures.push(...await audit());
    await library.getByRole('button',{name:'Create team'}).click();
    await library.locator('.team-summary').filter({hasText:'BASIL copy'}).waitFor({timeout:5000});
    await page.keyboard.press('Escape');
    await library.waitFor({state:'hidden'});
    assert(await libraryButton.evaluate(button => button === document.activeElement));
    await page.locator('article img').evaluateAll(images => Promise.all(images.map(i => i.decode())));
    await page.evaluate(async () => {
      await document.fonts.ready;
      for (const name of ['Audiowide', 'Space Grotesk', 'IBM Plex Mono']) {
        const loaded = await document.fonts.load('400 16px "' + name + '"');
        if (!loaded.length) throw Error('Missing bundled font: ' + name);
      }
    });
    await pause(700);

    if (process.env.COMMONS_SCREENSHOT) await page.screenshot({ path: process.env.COMMONS_SCREENSHOT, fullPage: true });
    const button = cards.filter({hasText:'Mira Sol'}).getByRole('button').first();
    await button.focus();
    await page.keyboard.press('Enter');
    await page.getByRole('dialog').waitFor({timeout: 3000});
    failures.push(...await audit());
    assert.equal(await page.getByRole('button',{name:'Assign Sprout from Pavilion Crew'}).count(),1);
    await page.keyboard.press('Escape');
    await page.getByRole('dialog').waitFor({state: 'hidden',timeout: 3000});
    assert(await button.evaluate(b => b === document.activeElement));
    await page.setViewportSize({width: 390, height: 844});
    assert(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth));
    await libraryButton.click();
    assert(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth));
    await page.keyboard.press('Escape');
    await page.locator('article').filter({hasText: 'Mira Sol'}).waitFor();
    await page.setViewportSize({width: 1280, height: 900});
    await page.getByText('This activity uses a fictional project').waitFor();
    assert.deepEqual(errors, []);
    assert.deepEqual(failures, []);
    await require('./avatar-browser.cjs')(browser, url);
    console.log('Demo Mode, portraits, keyboard and axe checks passed.');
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
