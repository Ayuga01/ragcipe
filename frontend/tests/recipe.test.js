import assert from 'node:assert/strict';
import test from 'node:test';
import { cookMinutes, recipeSite, recipeTitle, shoppingLines, stepSeconds, withSwaps } from '../src/utils/recipe.js';

const RECIPE = {
  title: 'Peas and Kale',
  ingredients: ['1 tbsp olive oil', '10 oz frozen kale, thawed', '1 onion'],
  instructions: ['Fry the onion.', 'Add kale for 10 minutes.'],
  missing_ingredients: ['frozen kale', 'olive oil', 'smoked tofu'],
  substitutions: [
    { original: 'frozen kale', substitute: 'spinach' },
    { original: 'kale', substitute: 'spinach' },
    { original: 'olive oil', substitute: 'None available' },
  ],
  note: '',
};
const KALE = { ingredient: '10 oz frozen kale, thawed', substitute: 'spinach' };
const METHOD = { amounts: ['10 oz spinach'], instructions: ['Fry the onion.', 'Add spinach for 2 minutes.'] };

test('missing foods and their swaps are matched to ingredient lines', () => {
  const lines = shoppingLines(RECIPE);
  assert.deepEqual(lines.map((line) => line.need), [true, true, false, true]);
  assert.deepEqual(lines.map((line) => line.swaps.length), [0, 1, 0, 0]);
  assert.equal(lines[3].text, 'smoked tofu');
});

test('a recipe without swaps is unchanged', () => {
  assert.equal(withSwaps(RECIPE, [], undefined), RECIPE);
});

test('a swapped recipe has the new food everywhere', () => {
  const cooked = withSwaps(RECIPE, [KALE], METHOD);
  assert.deepEqual(cooked.ingredients, ['1 tbsp olive oil', '10 oz spinach', '1 onion']);
  assert.deepEqual(cooked.instructions, METHOD.instructions);
  assert.equal(cooked.note, 'Swapped: spinach in place of 10 oz frozen kale, thawed.');
  // The old food must not come back as something to buy.
  assert.deepEqual(shoppingLines(cooked).map((line) => line.text), [...cooked.ingredients, 'smoked tofu']);
});

test('a swap still makes sense when the steps could not be rewritten', () => {
  const cooked = withSwaps({ ...RECIPE, note: 'Small batch.' }, [KALE], undefined);
  assert.equal(cooked.ingredients[1], 'spinach');
  assert.deepEqual(cooked.instructions, RECIPE.instructions);
  assert.match(cooked.note, /^Small batch\. The steps still name the original foods\. Use: spinach in place of/);
});

test('a swap for a food without its own line is added', () => {
  const swap = { ingredient: 'smoked tofu', substitute: 'tempeh' };
  const cooked = withSwaps(RECIPE, [swap], { amounts: ['200 g tempeh'], instructions: RECIPE.instructions });
  assert.equal(cooked.ingredients.at(-1), '200 g tempeh');
  assert.ok(!cooked.missing_ingredients.includes('smoked tofu'));
});

test('only web recipes with a safe address name their site', () => {
  const site = (source_url, source = 'web') => recipeSite({ source, source_url });
  assert.equal(site('https://www.seriouseats.com/fried-rice'), 'seriouseats.com');
  assert.equal(site('https://en.wikibooks.org/wiki/Cookbook:Rice', 'recipe book'), undefined);
  ['', undefined, 'not a link', 'javascript:alert(1)'].forEach((bad) => assert.equal(site(bad), undefined));
});

test('times and titles are read correctly', () => {
  assert.equal(cookMinutes({ cook_time: '1 hour 15 minutes' }), 75);
  assert.equal(cookMinutes({ cook_time: 'Unknown' }), Infinity);
  assert.equal(stepSeconds('Bake 30 to 35 minutes.'), 1800);
  assert.equal(stepSeconds('Stir well.'), 0);
  assert.equal(recipeTitle({ title: "Rosie'S Pesto" }), 'Rosie’s Pesto');
});
