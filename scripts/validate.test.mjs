import assert from 'node:assert/strict';
import test from 'node:test';
import { spawnSync } from 'node:child_process';
import { loadSources } from './lib.mjs';
import { validate } from './validate.mjs';

test('documented single-file CLI accepts a valid technology continuation', () => {
  const result = spawnSync(process.execPath, ['scripts/validate.mjs', 'src/content/tech/006-kafka-continued.yaml'], { encoding: 'utf8' });
  assert.equal(result.status, 0, result.stderr);
  assert.match(result.stdout, /Scoped validation/);
  assert.doesNotMatch(result.stdout, /deep dives still missing/);
});

test('scoped validation still rejects an invalid technology module', async () => {
  const sources = await loadSources({ only: ['src/content/tech/006-kafka-continued.yaml'] });
  sources.docs.find(d => d.data.tech).data.slides[0].mod = ['not-a-module'];
  assert.match(validate(sources, { partial: true }).errors.join('\n'), /unknown module/);
});

test('full validation still enforces required module coverage', async () => {
  const sources = await loadSources();
  for (const doc of sources.docs.filter(d => d.data.tech?.id === 'kafka')) {
    for (const slide of doc.data.slides) {
      slide.mod = [].concat(slide.mod || []).filter(m => m !== 'lab');
    }
  }
  assert.match(validate(sources).errors.join('\n'), /tech\/kafka: missing required module\(s\): lab/);
});
