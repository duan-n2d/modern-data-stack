import assert from 'node:assert/strict';
import test from 'node:test';
import { collect, probe } from './check-links.mjs';

const answer = (status) => async () => ({ ok: status < 400, status, body: null });
const fails = (error) => async () => { throw error; };

test('a page that is gone is told apart from a site that does not answer', async () => {
  assert.equal(await probe('https://x.test', { fetcher: answer(200) }), 'ok');
  assert.equal(await probe('https://x.test', { fetcher: answer(404) }), 'gone');
  assert.equal(await probe('https://x.test', { fetcher: answer(503) }), 'HTTP 503');
  assert.equal(await probe('https://x.test', { fetcher: fails(new DOMException('slow', 'TimeoutError')) }), 'TimeoutError');
  assert.equal(await probe('https://x.test', { fetcher: fails(Object.assign(new TypeError('fetch failed'), { cause: { code: 'ENOTFOUND' } })) }), 'gone');
});

test('a removed page that redirects to a start page is not reported as fine', async () => {
  const to = (url) => async () => ({ ok: true, status: 200, url });
  assert.match(await probe('https://x.test/guide/page.html', { fetcher: to('https://x.test/guide/') }), /redirected/);
  assert.match(await probe('https://x.test/guide/page.html', { fetcher: to('https://x.test/index.html') }), /redirected/);
  assert.equal(await probe('https://x.test/guide', { fetcher: to('https://x.test/guide/') }), 'ok');
  assert.equal(await probe('https://x.test/old/page', { fetcher: to('https://x.test/new/page') }), 'ok');
});

test('one failed attempt is repeated', async () => {
  let calls = 0;
  const fetcher = async () => { if (++calls === 1) throw new TypeError('reset'); return { ok: true, status: 200 }; };
  assert.equal(await probe('https://x.test', { fetcher }), 'ok');
});

test('links to files in this repository point at files that exist', async () => {
  const { broken, urls } = await collect();
  assert.deepEqual(broken, []);
  assert.ok(urls.size > 30);
});
