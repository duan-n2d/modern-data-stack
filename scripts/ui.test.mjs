// Browser tests for the deck. They bundle the current source and run it in the installed Chrome.
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { createServer } from 'node:http';
import { after, before, describe, test } from 'node:test';
import { chromium } from 'playwright-core';
import { bundle } from './build.mjs';
import { loadSources } from './lib.mjs';

/* Every slide that was online before 2026-12-25, in order. Links, bookmarks and progress use these keys. */
const published = (await readFile(new URL('./fixtures/published-keys.txt', import.meta.url), 'utf8')).trim().split(/\r?\n/);
/* Slides that went online on 2026-12-25. They have no #sN link. */
const newer = ['intro/levels', ...['one-pipeline-six-labs', 'lab-1-apply-a-change-log', 'lab-2-late-and-idle-streams', 'lab-3-publish-a-day-safely',
  'lab-4-recover-an-iceberg-table', 'lab-5-read-a-tenth-of-the-bytes', 'lab-6-the-revenue-report-is-too-high'].map((id) => 'practice/labs/' + id),
...['ingestion-and-cdc', 'stream-processing', 'lakehouse', 'orchestration-dbt-and-quality', 'reliability-and-incidents',
  'governance-performance-and-cost'].map((id) => 'practice/checks/check-' + id)];
const CDC = '#/practice/checks/check-ingestion-and-cdc';
let browser, server, url;

before(async () => {
  const html = bundle(await loadSources());
  server = createServer((req, res) => res.writeHead(200, { 'content-type': 'text/html; charset=utf-8' }).end(html)).listen(0, '127.0.0.1');
  await new Promise((done) => server.once('listening', done));
  url = `http://127.0.0.1:${server.address().port}/`;
  browser = await chromium.launch({ channel: 'chrome' });
});
after(async () => { await browser?.close(); server?.close(); });

/* Open the deck in a new profile. Any error in the page fails the test. */
async function open(t, hash = '', { storage = {}, ...options } = {}) {
  const context = await browser.newContext({ viewport: { width: 1280, height: 800 }, locale: 'en-US', ...options });
  const page = await context.newPage(), errors = [];
  page.on('pageerror', (e) => errors.push(e.message));
  page.on('console', (m) => { if (m.type() === 'error' && !/favicon/.test(m.location().url)) errors.push(m.text()); });
  await context.addInitScript((s) => { for (const k in s) if (localStorage.getItem(k) === null) localStorage.setItem(k, s[k]); }, storage);
  await page.goto(url + hash);
  t.after(async () => { await context.close(); assert.deepEqual(errors, []); });
  return page;
}
/* The key of the slide on screen. A link changes the address at once and the slide a moment later, so wait until they agree. */
const current = async (page) => (await page.waitForFunction(() => {
  const { key } = document.querySelector('.slide.active').dataset;
  return (!location.hash || location.hash === '#/' + key) && key;
})).jsonValue();

describe('deck', { concurrency: 6 }, () => {
test('every published link still opens the same slide', async (t) => {
  const page = await open(t);
  const wrong = await page.evaluate((keys) => keys.filter((key, i) => __DECK.find('#/' + key) !== key || __DECK.find('#s' + (i + 1)) !== key), published);
  assert.deepEqual(wrong, []);
  assert.deepEqual(await page.evaluate((keys) => keys.filter((key) => __DECK.find('#/' + key) !== key), newer), []);
  for (const hash of ['#/' + published[250], '#s251']) {
    await page.goto('about:blank');
    await page.goto(url + hash);
    assert.equal(await current(page), published[250]);
  }
  await page.goto('about:blank');
  await page.goto(url + '#s99999');
  assert.equal(await current(page), published.at(-1));
});

test('progress and bookmarks from earlier visits are kept', async (t) => {
  const seen = published.slice(0, 40), marks = [published[5], published[300]];
  const page = await open(t, '#/' + seen[3], { storage: { 'deck-seen-v2': JSON.stringify(seen), 'deck-bm-v2': JSON.stringify(marks) } });
  assert.match(await page.locator('#prog').textContent(), /: 40 \//);
  assert.deepEqual(await page.evaluate(() => JSON.parse(localStorage['deck-bm-v2'])), marks);
  assert.equal(await page.locator('#toc a.bmk').count(), 2);
});

test('a knowledge check works with the keyboard and remembers answers', async (t) => {
  const page = await open(t, CDC);
  const form = page.locator('.slide.active form').first(), result = form.locator('.q-result');
  await form.locator('button').focus();
  await page.keyboard.press('Enter');
  assert.match(await result.textContent(), /Choose an answer first/);
  await form.locator('input').first().focus();
  await page.keyboard.press('Space');
  await page.keyboard.press('Enter');
  assert.match(await result.textContent(), /Not quite/);
  await page.keyboard.press('ArrowDown'); // moves to the next option, not to the next slide
  assert.equal(await current(page), CDC.slice(2));
  assert.equal(await result.textContent(), '');
  await page.keyboard.press('Enter');
  assert.match(await result.textContent(), /Correct/);
  await page.keyboard.press('/'); // shortcuts still work from an answer
  assert.equal(await page.locator('#search').isVisible(), true);
  await page.keyboard.press('Escape');

  await page.reload();
  assert.match(await result.textContent(), /Correct/);
  await page.locator('#btn-lang').click();
  assert.match(await result.textContent(), /Đúng/);
  await form.locator('.q-result a').click();
  assert.equal(await current(page), 'practice/labs/lab-1-apply-a-change-log');
});

test('paths by level link to slides and mark visited steps', async (t) => {
  const page = await open(t, '#/intro/levels');
  assert.equal(await page.locator('.slide.active .path').count(), 3);
  const step = page.locator('.slide.active a[data-step="practice/labs/lab-1-apply-a-change-log"]');
  assert.equal(await step.evaluate((a) => a.classList.contains('seen')), false);
  await step.click();
  assert.equal(await current(page), 'practice/labs/lab-1-apply-a-change-log');
  await page.goBack();
  assert.equal(await current(page), 'intro/levels');
  assert.equal(await step.evaluate((a) => a.classList.contains('seen')), true);
});

test('panels take the focus, hide the slides and give the focus back', async (t) => {
  const page = await open(t, '#/' + published[20]);
  const focus = () => page.evaluate(() => document.activeElement.id || document.activeElement.className);
  for (const [button, target] of [['btn-search', 'q'], ['btn-ov', 'cur'], ['btn-graph', 'graph-q']]) {
    await page.locator('#' + button).click();
    assert.equal(await focus(), target);
    assert.equal(await page.locator('#stage').evaluate((el) => el.inert), true);
    await page.keyboard.press('ArrowRight'); // the slides behind stay where they are
    await page.keyboard.press('Escape');
    assert.equal(await focus(), button);
    assert.equal(await page.locator('#stage').evaluate((el) => el.inert), false);
  }
  // Only one panel is open at a time, and the contents button brings the contents back.
  await page.locator('#btn-search').click();
  await page.locator('#btn-ov').click();
  assert.equal(await page.locator('#search').isVisible(), false);
  await page.locator('#btn-toc').click();
  assert.equal(await page.locator('#ov').isVisible(), false);
  assert.equal(await page.locator('#toc').isVisible(), true);
  // Shortcuts do not reach the deck behind the graph.
  await page.locator('#btn-graph').click();
  await page.locator('.graph-node').first().focus();
  for (const key of ['Space', 'ArrowRight', 'm', 'o', '/']) await page.keyboard.press(key);
  assert.equal(await page.locator('.graph-node.selected').count(), 1);
  assert.equal(await page.locator('#toc').isVisible() && !(await page.locator('#search').isVisible()), true);
  await page.keyboard.press('Escape');
  assert.equal(await current(page), published[20]);
});

test('panels opened with shortcuts start clean and never lose the focus', async (t) => {
  const page = await open(t, '#/' + published[20]);
  const focused = () => page.evaluate(() => document.activeElement.dataset.key || document.activeElement.id || document.activeElement.getAttribute('href') || document.activeElement.tagName);
  await page.keyboard.press('g');
  assert.equal(await page.locator('#graph-q').inputValue(), '');
  await page.mouse.click(1200, 760); // an empty place: the focus must not reach the buttons behind the graph
  for (let i = 0; i < 3; i++) { await page.keyboard.press('Tab'); assert.ok(!['prev', 'next'].includes(await focused())); }
  await page.keyboard.press('Escape');
  assert.equal(await focused(), published[20]);

  await page.keyboard.press('/');
  await page.keyboard.type('checklist');
  assert.ok(await page.locator('#results button').count() > 0);
  await page.keyboard.press('Escape');
  await page.keyboard.press('l');
  await page.keyboard.press('/');
  const typed = await page.locator('#q').inputValue(), found = await page.locator('#found').textContent();
  assert.ok(typed ? /Tìm thấy/.test(found) : found === '', 'the results match the box and the language');
  await page.keyboard.press('Escape');

  await page.keyboard.press('o');
  await page.keyboard.press('l');
  assert.equal(await focused(), published[20]);
  await page.locator('#toc a[data-s="4"]').focus();
  const link = await focused();
  await page.keyboard.press('b');
  assert.equal(await focused(), link);
  await page.keyboard.press('m');
  assert.equal(await focused(), published[20]);
});

test('the contents panel works on a phone', async (t) => {
  const page = await open(t, '#/tech/kafka/' + published.find((k) => k.startsWith('tech/kafka/')).slice(11), { viewport: { width: 360, height: 740 } });
  await page.locator('#btn-toc').click();
  const link = page.locator('#toc a[aria-current]');
  assert.equal(await link.evaluate((a) => a === document.activeElement), true);
  await page.waitForTimeout(250); // the panel slides in
  assert.equal(await link.evaluate((a) => { const r = a.getBoundingClientRect(); return a.contains(document.elementFromPoint(r.x + 20, r.y + 10)); }), true);
  await page.locator('#toc a[data-s="0"]').click();
  assert.equal(await page.evaluate(() => document.activeElement.dataset.key), await current(page));
  assert.match(await current(page), /^l01\//);

  // Turning a tablet makes room for the panel, so the slide becomes usable again.
  await page.locator('#btn-toc').click();
  const inert = () => page.locator('#stage').evaluate((el) => el.inert);
  assert.equal(await inert(), true);
  await page.setViewportSize({ width: 1280, height: 800 });
  await page.waitForFunction(() => !document.getElementById('stage').inert);
  await page.setViewportSize({ width: 768, height: 1024 });
  await page.waitForFunction(() => document.getElementById('stage').inert);
  await page.keyboard.press('Escape');
  assert.equal(await inert(), false);
});

test('Back returns to the slide you jumped from', async (t) => {
  const page = await open(t);
  await page.keyboard.press('ArrowRight');
  const start = await current(page);
  assert.equal(await page.evaluate(() => document.activeElement.dataset.key), start, 'the new slide has the focus');
  await page.locator('#toc a[data-s="4"]').click();
  assert.match(await current(page), /^l05\//);
  await page.keyboard.press('/');
  await page.keyboard.type('spark');
  assert.match(await page.locator('#found').textContent(), /first 40 shown/);
  assert.match(await page.locator('#results button b').first().textContent(), /spark/i, 'title matches come first');
  await page.locator('#q').fill('&');
  assert.doesNotMatch(await page.locator('#results').textContent(), /&(amp|lt|gt);/);
  await page.locator('#q').fill('spark');
  await page.locator('#results button').first().click();
  await page.goBack();
  assert.match(await current(page), /^l05\//);
  await page.keyboard.press('o');
  await page.goBack();
  assert.equal(await current(page), start);
  assert.equal(await page.locator('#ov').isVisible(), false, 'Back closes an open panel');
});

test('sections and unknown links open a slide', async (t) => {
  const page = await open(t);
  const find = (hash) => page.evaluate((h) => __DECK.find(h), hash);
  assert.equal(await find('#/l03'), published.find((k) => k.startsWith('l03/')));
  assert.equal(await find('#/tech'), published.find((k) => k.startsWith('tech/')));
  for (const hash of ['#/constructor', '#/no-such-slide', '#/', '#x']) assert.equal(await find(hash), null);
  await page.locator('.slide.active a[href="#/l03"]').click();
  assert.match(await current(page), /^l03\//);
  await page.evaluate(() => { location.hash = '#/toString'; });
  await page.waitForFunction(() => location.hash === '#/intro/title');
});

test('Space reads a tall slide to its end, and arrows scroll wide code', async (t) => {
  const page = await open(t, '#/' + published[20], { viewport: { width: 1280, height: 420 } });
  const slide = page.locator('.slide.active');
  const max = await slide.evaluate((el) => el.scrollHeight - el.clientHeight);
  assert.ok(max > 100, 'this test needs a tall slide');
  await page.keyboard.press('Space');
  assert.equal(await current(page), published[20]);
  assert.ok(await slide.evaluate((el) => el.scrollTop) > 0);
  for (let i = 0; i < 20 && (await current(page)) === published[20]; i++) await page.keyboard.press('Space');
  assert.equal(await current(page), published[21]);

  const key = await page.evaluate(() => __DECK.slides.find((s, i) => {
    __DECK.go(i);
    const pre = document.querySelector('.slide.active pre');
    return pre && pre.scrollWidth - pre.clientWidth > 80;
  }).key);
  const pre = page.locator('.slide.active pre').first();
  await pre.focus();
  await pre.evaluate((el) => { el.scrollLeft = el.scrollWidth - el.clientWidth - 10; });
  await page.keyboard.press('ArrowRight');
  assert.equal(await current(page), key, 'the slide stays while 10px of code are hidden');
  await pre.evaluate((el) => { el.scrollLeft = el.scrollWidth; });
  await page.keyboard.press('ArrowRight');
  assert.notEqual(await current(page), key);
});

test('two open tabs keep each other\'s progress and bookmarks', async (t) => {
  const page = await open(t, '#/' + published[10]), other = await page.context().newPage();
  await other.goto(url + '#/' + published[30]);
  await page.locator('#btn-bm').click();
  await page.keyboard.press('ArrowRight');
  await other.waitForFunction((key) => document.querySelector(`#toc a.bmk[href="#/${key}"]`), published[10], { polling: 100 }); // a tab in the background draws no frames
  await other.locator('#btn-bm').click();
  await other.keyboard.press('ArrowRight');
  const saved = await other.evaluate(() => [JSON.parse(localStorage['deck-bm-v2']), JSON.parse(localStorage['deck-seen-v2'])]);
  assert.deepEqual(saved, [[published[10], published[30]], [published[10], published[30], published[11], published[31]]]);
});

test('damaged saved data does not stop the deck', async (t) => {
  const page = await open(t, CDC, { storage: { 'deck-seen-v2': 'null', 'deck-bm-v2': '"x"', 'deck-quiz-v1': '[null, ["resurrected-delete", "1\\"]"]]' } });
  assert.equal(await current(page), CDC.slice(2));
});

for (const lang of ['en', 'vi']) test(`every slide renders and fits a phone (${lang})`, async (t) => {
  const page = await open(t, '', { viewport: { width: 360, height: 740 }, storage: { 'deck-lang': lang } });
  const wide = await page.evaluate(() => __DECK.slides.map((s, i) => {
    __DECK.go(i);
    const el = document.querySelector('.slide.active');
    return el.textContent.trim() && el.scrollWidth <= el.clientWidth ? null : `${s.key}: ${el.scrollWidth} > ${el.clientWidth}`;
  }).filter(Boolean));
  assert.deepEqual(wide, []);
  const cut = await page.evaluate(() => [...document.querySelectorAll('.topbar .ib')].filter((b) => {
    const r = b.getBoundingClientRect();
    return r.left < 0 || r.right > innerWidth || r.width < 24 || !b.contains(document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2));
  }).map((b) => b.id));
  assert.deepEqual(cut, [], 'header buttons that cannot be reached');
});
});
