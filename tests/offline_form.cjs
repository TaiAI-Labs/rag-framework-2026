// Exercise the generated event handlers against a small in-memory DOM.
// The Python test supplies only the project's synthetic three-work fixture.
'use strict';
const assert = require('node:assert/strict');
const {Blob} = require('node:buffer');
const {webcrypto} = require('node:crypto');
const {readFileSync} = require('node:fs');
const {runInNewContext} = require('node:vm');
const {page, bundle, reader, answers, other} = JSON.parse(readFileSync(0, 'utf8'));
const suite = JSON.parse(bundle);
assert.deepEqual(suite.works.map(x => x.bundle.work.work_id), ['fixture-1','fixture-2','fixture-3']);

const elements = new Map(), events = {}, downloads = [];
for (const match of page.matchAll(/<[^>]*\bid="(\w+)"[^>]*>/g)) {
  const [, id] = match;
  assert(!elements.has(id));
  elements.set(id, {
    value: '', hidden: /\bhidden\b/.test(match[0]), disabled: /\bdisabled\b/.test(match[0]),
    options: [], add(option) { this.options.push(option); },
    closest() { return false; }
  });
}
const get = id => { assert(elements.has(id), id); return elements.get(id); };
const labels = Array.from(page.matchAll(/data-choice="(\w+)"/g), ([,choice]) =>
  ({dataset: {choice}, setAttribute(key, value) { this[key] = value; }}));
assert.deepEqual(labels.map(b => b.dataset.choice), ['important','other','uncertain']);
const document = {
  getElementById: get, querySelectorAll: () => labels, body: {append() {}},
  createElement(type) {
    assert.equal(type,'a');
    return {click() { downloads.push([this.download, this.href]); }, remove() {}};
  }
};
let replace = false;
const context = {
  document, crypto: webcrypto, Blob, TextDecoder,
  Option: function(text,value) { this.text = text; this.value = value; },
  URL: {createObjectURL: blob => blob, revokeObjectURL() {}},
  addEventListener(key, fn) { events[key] = fn; },
  setTimeout(fn) { fn(); }, confirm: () => replace
};
const script = page.match(/<script>([\s\S]*)<\/script>/)[1];
runInNewContext(script, context, {timeout: 3000});
function file(id, text) {
  const input = get(id);
  input.files = [new Blob([text])];
  return input.onchange({target:input});
}
function key(key) {
  events.keydown({key, target:get('text'), preventDefault() {}});
}
function jump(i) {
  get('chapter').value = String(i);
  get('chapter').onchange({target:get('chapter')});
}
async function save(id) {
  const before = downloads.length;
  get(id).onclick();
  assert.equal(downloads.length, before+1);
  const [name, blob] = downloads[before];
  assert.equal(name, reader + (id === 'draft' ? '-nhap.json' : '-hoan-tat.json'));
  return JSON.parse(await blob.text());
}

async function test() {
  assert(get('bundle').disabled);
  await file('bundle',bundle);
  assert(get('review').hidden);
  get('ready').checked = true;
  get('ready').onchange();
  await file('bundle',bundle+' ');
  assert.equal(get('notice').className,'issue');
  assert(!get('bundle').disabled && get('review').hidden);
  await file('bundle',bundle);
  assert(get('entry').hidden && !get('review').hidden && get('ready').disabled);
  assert.equal(get('progress').max,36);
  assert.equal(get('progress').value,0);
  assert.equal(new Set(get('chapter').options.map(o => o.text)).size,6);
  for (const i of [1,5,2,0,4,3]) {
    jump(i);
    const chapter = suite.works[Math.floor(i/2)].bundle.chapters[i%2];
    assert.equal(get('number').value,String(i*6+1));
    assert.equal(get('chapter').value,String(i));
    assert.equal(get('text').textContent,chapter.sentences[0].text);
    assert.equal(get('whole').textContent,chapter.text);
    assert.equal(get('previousText').textContent,'Đầu đoạn trích');
  }
  jump(0);
  key('1');
  assert.equal(labels[0]['aria-pressed'],'true');
  jump(2);
  assert.equal(labels[0]['aria-pressed'],'false'); // same sentence ID in another work
  labels[2].onclick();
  assert.equal(get('progress').value,2);
  assert(get('final').disabled);
  get('final').onclick();
  assert.equal(downloads.length,0);
  const draft = await save('draft');
  key('0');
  assert.equal(get('progress').value,1);
  await file('resume',JSON.stringify(draft));
  assert.equal(get('progress').value,1); // declined replacement
  replace = true;
  await file('resume',JSON.stringify(draft));
  assert.equal(get('progress').value,2);
  assert.equal(get('number').value,'2');
  for (const invalid of [other, {...draft,suite_digest:'stale'}, {...draft,extra:true}]) {
    await file('resume',JSON.stringify(invalid));
    assert.equal(get('notice').className,'issue');
    assert.deepEqual(await save('draft'),draft);
  }
  jump(0);
  key('n');
  assert.equal(get('number').value,'2');
  key('ArrowLeft');
  for (const work of answers.reviews) {
    for (const value of Object.values(work.review.labels)) {
      labels.find(b => b.dataset.choice === value).onclick();
      key('ArrowRight');
    }
  }
  assert.equal(get('number').value,'36');
  assert(get('next').disabled && get('blank').disabled && !get('final').disabled);
  const submitted = await save('final');
  assert.deepEqual(submitted,answers);
  get('saved').onclick();
  events.beforeunload({preventDefault() { assert.fail('saved state'); }});
  get('clear').onclick();
  assert(get('final').disabled && get('saved').hidden);
  let warned = false;
  events.beforeunload({preventDefault() { warned = true; }});
  assert(warned);
  process.stdout.write(JSON.stringify(submitted));
}
test().catch(e => { console.error(e); process.exitCode = 1; });
