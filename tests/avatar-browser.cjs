// Exercise the live UI against a fixed snapshot without starting a live daemon.
const assert = require('node:assert/strict');

module.exports = async function checkAvatars(browser, url) {
  const page = await browser.newPage({ viewport: { width: 1440, height: 960 } });
  try {
    const payload = await (await page.request.get(url + '/api/workspaces')).json();
    payload.replay = false;
    const project = payload.projects[0];
    const people = project.personas;
    // Save a real PNG through the isolated demo's in-memory character library.
    const portrait = require('node:fs').readFileSync(require.resolve('../assets/avatars/basil-ada.png'));
    const saved = await page.request.post(url + '/api/library', {
      headers: { 'X-CommuniCore': '1', Origin: url },
      data: { action: 'character', name: 'Custom avatar', theme: 'Test',
        animation: {preset: 'botanical', overrides: {thinking: 'bouncing-dots', done: 'star-burst'}},
        portrait: 'data:image/png;base64,' + portrait.toString('base64') }
    });
    assert.equal(saved.ok(), true);
    const custom = (await saved.json()).library.characters.find(p => p.name === 'Custom avatar');
    people.push(custom);
    const agents = ['thinking', 'tool', 'idle', 'stale', 'done', 'error'].map((status, i) => ({
      workspace: project.label, agent_id: people[i].id, runtime_id: 'fixture-' + i,
      status, current_task: 'Fixture task', turn_count: 1, ide_open: true,
      ts: new Date().toISOString()
    }));
    await page.route('**/api/workspaces', route => route.fulfill({ json: payload }));
    await page.route('**/api/agents', route => route.fulfill({ json: agents }));
    await page.addInitScript(() => {
      window.EventSource = class extends EventTarget {
        constructor() {
          super();
          window.feed = this;
          queueMicrotask(() => this.onopen());
        }
      };
    });
    // Use the demo layout with a deterministic snapshot to inspect simultaneous
    // customizations without sending any status events to the server.
    people[0].animation = {preset: 'botanical', overrides: {thinking: 'bouncing-dots', done: 'star-burst', error: 'leaf-fold'}};
    people[1].animation = {preset: 'calm', overrides: {tool: 'scanning-ring'}};
    people[2].animation = {preset: 'classic', overrides: {idle: 'floating'}};
    payload.replay = true;
    await page.goto(url);
    await page.locator('.demo-project-note').waitFor();
    assert.equal(await page.locator('.project-browse').count(), 0);
    for (const id of ['bouncing-dots', 'scanning-ring', 'floating']) {
      await page.locator('article .fx-' + id).first().waitFor({timeout: 5000});
    }
    if (process.env.PRESET_SCREENSHOTS) {
      await page.waitForTimeout(1400); // Capture after the staggered card entrance.
      await page.locator('.roster').screenshot({path: process.env.PRESET_SCREENSHOTS + '-dashboard.png'});
    }
    payload.replay = false;
    await page.reload();
    const avatars = page.locator('article app-animated-avatar');
    const motion = page.getByLabel('Motion preference');
    await avatars.nth(5).waitFor();
    const folder = page.getByLabel('Project folder path');
    const browse = page.locator('.project-browse');
    let selected = null;
    await page.route('**/api/workspaces/browse', route => {
      assert.equal(route.request().method(), 'POST');
      assert.equal(route.request().headers()['x-communicore'], '1');
      return route.fulfill({ json: {path: selected} });
    });
    await folder.fill('manual path');
    await browse.press('Enter');
    await page.getByText('Folder selection cancelled.').waitFor({state: 'attached'});
    assert.equal(await folder.inputValue(), 'manual path');
    selected = 'C:/Projects/Example Project';
    await browse.click();
    await page.waitForFunction(path => document.querySelector('#project-path').value === path, selected);
    assert.equal(await folder.inputValue(), selected);
    if (process.env.PRESET_SCREENSHOTS) {
      await page.locator('.project-add').screenshot({path: process.env.PRESET_SCREENSHOTS + '-browse.png'});
    }
    assert.equal(await avatars.count(), 6);
    await avatars.locator('img').evaluateAll(images => Promise.all(images.map(i => i.decode())));
    const counts = () => avatars.evaluateAll(nodes => nodes.map(n => n.getAnimations({subtree:true}).length));
    const initial = await counts();
    assert(initial.slice(0, 4).every(n => n > 0));
    assert.deepEqual(initial.slice(4), [0, 0]);
    assert.equal(await avatars.locator('.status-orbit.idle').count(), 2);
    await page.evaluate(() => {
      window.loops = document.querySelector('app-animated-avatar').getAnimations({subtree:true});
      Object.defineProperty(document, 'visibilityState', { value: 'hidden', configurable: true });
      document.dispatchEvent(new Event('visibilitychange'));
    });
    await page.waitForFunction(() => window.loops.every(a => a.playState === 'paused'));
    await page.evaluate(() => {
      delete document.visibilityState;
      document.dispatchEvent(new Event('visibilitychange'));
    });
    await page.waitForFunction(() => window.loops.every(a => a.playState === 'running'));
    for (const [width, height] of [[1440, 960], [390, 844]]) {
      await page.setViewportSize({width, height});
      await avatars.first().scrollIntoViewIfNeeded();
      assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
      if (process.env.AVATAR_SCREENSHOTS) {
        await page.locator('.roster').screenshot({path: process.env.AVATAR_SCREENSHOTS + '-' + width + '.png'});
      }
    }
    await page.emulateMedia({ reducedMotion: 'reduce' });
    await page.waitForFunction(() => !document.querySelector('app-animated-avatar').getAnimations({subtree:true}).length);
    assert((await counts()).every(n => n === 0));
    for (const value of ['full', 'subtle', 'off']) {
      await motion.selectOption(value);
      await page.waitForFunction(enabled => {
        const animations = document.querySelector('app-animated-avatar').getAnimations({subtree:true});
        return enabled ? animations.some(a => a.effect.getTiming().iterations === Infinity) : !animations.length;
      }, value !== 'off');
    }
    await page.emulateMedia({ reducedMotion: 'no-preference' });
    await page.reload();
    await avatars.nth(5).waitFor();
    assert.equal(await motion.inputValue(), 'off');
    assert((await counts()).every(n => n === 0));
    await motion.selectOption('system');
    await page.waitForFunction(() => document.querySelector('app-animated-avatar').getAnimations({subtree:true}).length > 0);
    // A repeated task must not trigger a second bounce or shake.
    for (const status of ['done', 'error']) {
      const update = { ...agents[0], status };
      await page.evaluate(item => window.feed.onmessage({ data: JSON.stringify(item) }), update);
      await avatars.first().locator('.status-orbit.' + status).waitFor();
      await avatars.first().locator(status === 'done' ? '.fx-star-burst' : '.fx-leaf-fold').waitFor({timeout: 3000});
      await avatars.first().evaluate(async node => {
        const effects = node.getAnimations({subtree:true});
        if (!effects.length) throw Error('Missing transition');
        await Promise.all(effects.map(effect => effect.finished));
      });
      await page.evaluate(item => window.feed.onmessage({ data: JSON.stringify(item) }),
        { ...update, current_task: 'Repeated ' + status });
      await page.getByText('Repeated ' + status).waitFor();
      assert.equal((await counts())[0], 0);
    }
    const reassign = async id => {
      await page.evaluate(item => window.feed.onmessage({ data: JSON.stringify(item) }),
        { ...agents[0], status: 'done', agent_id: id });
    };
    await reassign(custom.id);
    await page.locator('article').getByText('Custom avatar', {exact:true}).waitFor();
    const image = avatars.first().locator('img');
    await image.evaluate(img => img.decode());
    assert.equal(await image.getAttribute('src'), custom.avatar_url);
    assert.equal((await counts())[0], 0);
    await reassign('overflow-123');
    await page.waitForFunction(() => document.querySelector('app-animated-avatar img').src.includes('/media/overflow-123'));
    await image.evaluate(img => img.decode());
    assert.equal((await counts())[0], 0);
    console.log('Live fixture, motion settings, custom and fallback portraits and avatar transitions passed.');
  } finally {
    await page.close();
  }
};
