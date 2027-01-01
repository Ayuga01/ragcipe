import assert from 'node:assert/strict';
import test from 'node:test';
import { describeStep, readSearch, searchSteps } from '../src/utils/progress.js';

const states = (started) => searchSteps(started).map(({ id, state }) => `${id}:${state}`);
const answer = (...chunks) => new Response(new ReadableStream({
  start(controller) {
    chunks.forEach((chunk) => controller.enqueue(chunk));
    controller.close();
  },
}));
const bytes = (text) => new TextEncoder().encode(text);

test('the web step only shows when the web is searched', () => {
  assert.deepEqual(states([]), ['book:next', 'choose:next']);
  assert.deepEqual(states(['book']), ['book:now', 'choose:next']);
  assert.deepEqual(states(['book', 'choose']), ['book:done', 'choose:now']);
  // A server from before swaps were found separately still reports that step.
  assert.deepEqual(states(['book', 'choose', 'swaps']), ['book:done', 'choose:now']);
  assert.deepEqual(states(['book', 'web']), ['book:done', 'web:now', 'choose:next']);
});

test('the sentence follows the step', () => {
  assert.equal(describeStep([], 2), undefined);
  assert.match(describeStep(['book', 'choose'], 3), /amounts for 3\.$/);
});

test('lines are read even when they arrive in pieces', async () => {
  const all = bytes('{"step":"book"}\n{"step":"choose"}\n{"result":{"recipes":[{"title":"Crème"}]}}\n');
  const cut = all.indexOf(0xc3) + 1; // in the middle of the è
  const seen = [];
  const result = await readSearch(
    answer(all.slice(0, 9), all.slice(9, cut), all.slice(cut)),
    (step) => seen.push(step),
  );
  assert.deepEqual(seen, ['book', 'choose']);
  assert.equal(result.recipes[0].title, 'Crème');
});

test('errors and cut connections are reported', async () => {
  await assert.rejects(readSearch(answer(bytes('{"error":"boom"}\n')), () => {}), /^Error: boom$/);
  await assert.rejects(readSearch(answer(bytes('{"step":"book"}\n')), () => {}), /closed early/);
});
