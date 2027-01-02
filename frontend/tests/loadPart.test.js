import assert from 'node:assert/strict';
import { beforeEach, test } from 'node:test';
import { loadPart } from '../src/utils/loadPart.js';

const gone = () => Promise.reject(new TypeError('Failed to fetch dynamically imported module'));
const outcome = (promise) => Promise.race([
  promise.then(() => 'loaded', () => 'failed'),
  new Promise((done) => { setTimeout(done, 20, 'waiting'); }),
]);

let reloads;
let online;
let kept;
beforeEach(() => {
  reloads = 0;
  online = true;
  kept = {};
  globalThis.window = { location: { reload: () => { reloads += 1; } } };
  globalThis.sessionStorage = {
    getItem: (key) => kept[key] ?? null,
    setItem: (key, value) => { kept[key] = String(value); },
  };
  globalThis.fetch = async () => {
    if (!online) throw new TypeError('Failed to fetch');
    return { ok: true };
  };
});

test('a part that loads is passed on', async () => {
  assert.equal(await loadPart(async () => 'page'), 'page');
  assert.equal(reloads, 0);
});

test('a missing file reloads the site, and nothing else is shown meanwhile', async () => {
  assert.equal(await outcome(loadPart(gone)), 'waiting');
  assert.equal(reloads, 1);
});

test('a file that is still missing after the reload is an error, not a loop', async () => {
  await outcome(loadPart(gone));
  assert.equal(await outcome(loadPart(gone)), 'failed');
  assert.equal(reloads, 1);
});

test('two missing files reload once', async () => {
  assert.deepEqual(await Promise.all([outcome(loadPart(gone)), outcome(loadPart(gone))]), ['waiting', 'waiting']);
  assert.equal(reloads, 1);
});

test('without a connection the page stays, and a later try can still reload', async () => {
  online = false;
  assert.equal(await outcome(loadPart(gone)), 'failed');
  assert.equal(reloads, 0);
  online = true;
  assert.equal(await outcome(loadPart(gone)), 'waiting');
  assert.equal(reloads, 1);
});

test('without storage it never reloads, as it could not tell a loop', async () => {
  globalThis.sessionStorage = { getItem() { throw new Error('blocked'); } };
  assert.equal(await outcome(loadPart(gone)), 'failed');
  assert.equal(reloads, 0);
});
