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

test('scoped validation accepts a file that links to other files', async () => {
  const sources = await loadSources({ only: ['src/content/practice/001-labs.yaml'] });
  assert.deepEqual(validate(sources, { partial: true }).errors, []);
});

test('scoped validation still rejects an invalid technology module', async () => {
  const sources = await loadSources({ only: ['src/content/tech/006-kafka-continued.yaml'] });
  sources.docs.find(d => d.data.tech).data.slides[0].mod = ['not-a-module'];
  assert.match(validate(sources, { partial: true }).errors.join('\n'), /unknown module/);
});

test('quiz, checked and link mistakes are reported', async () => {
  const sources = await loadSources();
  const slides = (id) => sources.docs.filter(d => (d.data.practice || {}).id === id).flatMap(d => d.data.slides);
  const [first, second] = slides('checks');
  first.questions[0].answer = 9;
  first.questions[1].slide = 'l02/no-such-slide';
  second.questions[1].options[0] = '';
  second.questions[0].id = first.questions[2].id;
  slides('labs')[0].checked = { on: '2099-01-01' };
  slides('labs')[1].t.vi = 'doanh thu nhân ??i';
  slides('labs')[2].t.vi = 'Van hanh Kafka: lag va retention';
  slides('labs')[3].t.vi = 'Recover the table and keep the rows';
  slides('labs')[4].t.vi = 'Backup, point-in-time recovery'; // technical terms are fine
  sources.docs.find(d => d.data.curriculum).data.curriculum.tracks[0].goal = '';
  const structure = validate(sources).errors.join('\n');
  assert.match(structure, /answer must be the number of an option/);
  assert.match(structure, /at least two options, none of them empty/);
  assert.match(structure, /checked\.on must be a date/);
  assert.match(structure, /checked needs refs/);
  assert.match(structure, /mojibaked/);
  assert.equal(structure.match(/is not Vietnamese or has lost its accents/g).length, 2);
  assert.match(structure, /track "foundation" needs/);

  // Links and ids are compared after every slide has the right structure.
  first.questions[0].answer = 1;
  second.questions[1].options[0] = 'x';
  delete slides('labs')[0].checked;
  for (const i of [1, 2, 3]) slides('labs')[i].t.vi = 'Tiêu đề';
  slides('labs')[1].after = [{ links: [[{ en: 'Gone', vi: 'Đã mất' }, '#/l03/gone'], [{ en: 'Labs', vi: 'Lab' }, 'practice/labs/one-pipeline-six-labs'], 'https://x.test/no-label'] }];
  sources.docs.find(d => d.data.curriculum).data.curriculum.tracks[0].goal = { en: 'Goal', vi: 'Mục tiêu' };
  const links = validate(sources).errors.join('\n');
  assert.match(links, /links to slide "l02\/no-such-slide", which does not exist/);
  assert.match(links, /links to slide "l03\/gone", which does not exist/);
  assert.match(links, /links to slide "practice\/labs\/one-pipeline-six-labs" without "#\/"/);
  assert.match(links, /links to slide "https:\/\/x\.test\/no-label"/);
  assert.match(links, /is used twice/);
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
