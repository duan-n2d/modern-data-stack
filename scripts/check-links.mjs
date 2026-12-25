// Check the links in the slides, the README files and the labs.
// A page that is gone (404, 410, unknown host) fails the check. A site that does not answer, limits requests
// or has a server error is reported but does not fail it: that says nothing about the link.
import { existsSync } from 'node:fs';
import { readdir, readFile } from 'node:fs/promises';
import { dirname, extname, join, relative, resolve } from 'node:path';
import { isMain, root } from './lib.mjs';

const EXAMPLE_HOST = /(^|\.)example(\.com)?$|^(localhost|polaris|minio|schema-registry)$/;
/* Links to this repository's main branch are checked on disk, so a new file can be linked before it is merged. */
const OWN = /^https:\/\/github\.com\/duan-n2d\/modern-data-stack\/(?:blob|tree)\/main\/([^#?]+)/;
const HEADERS = { 'user-agent': 'modern-data-stack-link-check/1.0' };

async function* walk(dir, extensions) {
  for (const entry of await readdir(dir, { withFileTypes: true })) {
    if (['work', 'node_modules', '__pycache__'].includes(entry.name)) continue;
    const file = join(dir, entry.name);
    if (entry.isDirectory()) yield* walk(file, extensions);
    else if (extensions.includes(extname(file))) yield file;
  }
}

/* Returns { urls: Map(url -> files), broken: [message] }. */
export async function collect() {
  const files = [resolve(root, 'README.md')];
  for await (const f of walk(resolve(root, 'src'), ['.yaml', '.yml', '.js'])) files.push(f);
  for await (const f of walk(resolve(root, 'labs'), ['.md'])) files.push(f);
  const urls = new Map(), broken = [];
  for (const file of files) {
    const text = await readFile(file, 'utf8'), name = relative(root, file);
    for (const match of text.matchAll(/https?:\/\/[A-Za-z0-9._~:/?#\[\]@!$&'*+,;=%-]+/g)) {
      const value = match[0].replace(/[.,;:\]']+$/, '');
      let url;
      try { url = new URL(value); } catch { broken.push(`invalid URL ${value} (${name})`); continue; }
      if (EXAMPLE_HOST.test(url.hostname)) continue;
      const own = OWN.exec(url.href);
      if (own) { if (!existsSync(resolve(root, decodeURIComponent(own[1])))) broken.push(`missing file ${own[1]} (${name})`); continue; }
      url.hash = '';
      urls.set(url.href, [...(urls.get(url.href) || []), name]);
    }
    if (file.endsWith('.md')) for (const match of text.matchAll(/\]\((?!https?:|#|mailto:)([^)#\s]+)/g)) {
      if (!existsSync(resolve(dirname(file), match[1]))) broken.push(`missing file ${match[1]} (${name})`);
    }
  }
  return { urls, broken, files: files.length };
}

/* Some documentation sites answer a removed page by sending the reader to a start page above it. */
function movedUp(from, to) {
  const before = new URL(from).pathname, after = new URL(to || from).pathname.replace(/index\.html$/, '');
  return after.endsWith('/') && after !== before && before.startsWith(after);
}

/* 'ok', 'gone' or a reason why the answer is unknown. */
export async function probe(url, { fetcher = fetch, attempts = 2, timeoutMs = 10000 } = {}) {
  let reason = '';
  for (let i = 0; i < attempts; i++) {
    try {
      let r = await fetcher(url, { method: 'HEAD', redirect: 'follow', signal: AbortSignal.timeout(timeoutMs), headers: HEADERS });
      if (!r.ok) { // some sites answer HEAD wrongly
        r = await fetcher(url, { redirect: 'follow', signal: AbortSignal.timeout(timeoutMs), headers: HEADERS });
        if (r.body) await r.body.cancel();
      }
      if (r.ok) return movedUp(url, r.url) ? `redirected to ${r.url}` : 'ok';
      if (r.status === 404 || r.status === 410) return 'gone';
      reason = `HTTP ${r.status}`;
    } catch (err) {
      const code = err.cause && err.cause.code;
      if (code === 'ENOTFOUND') return 'gone';
      reason = code || err.name;
    }
  }
  return reason;
}

if (isMain(import.meta.url)) {
  const { urls, broken, files } = await collect();
  const queue = [...urls.keys()], unknown = [];
  await Promise.all(Array.from({ length: 12 }, async () => {
    for (let url = queue.shift(); url; url = queue.shift()) {
      const result = await probe(url), where = urls.get(url).join(', ');
      if (result === 'gone') broken.push(`${url} (${where})`);
      else if (result !== 'ok') unknown.push(`${result} ${url} (${where})`);
    }
  }));
  unknown.forEach((m) => console.warn(`Not verified: ${m}`));
  broken.forEach((m) => console.error(`Broken link: ${m}`));
  console.log(`Checked ${urls.size} unique URLs from ${files} files: ${broken.length} broken, ${unknown.length} not verified.`);
  if (broken.length) process.exitCode = 1;
}
