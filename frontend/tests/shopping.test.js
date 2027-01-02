import assert from 'node:assert/strict';
import test from 'node:test';
import { addItems, byAisle, isWater, listText, restoreShopping, shoppingItem } from '../src/utils/shopping.js';

const list = (...texts) => texts.map((text) => shoppingItem(text, 'Stew'));

test('foods are sorted into the aisles of a shop', () => {
  const aisle = (text) => byAisle([shoppingItem(text)])[0][0];
  const expected = {
    'Fruit and vegetables': ['1 ⅓ large potatoes', '½ bunch fresh parsley, chopped', '1 green bell pepper', 'lime juice'],
    'Meat and fish': ['500 g ground beef', '2 salmon fillets', '200 g shrimp'],
    'Dairy, eggs and tofu': ['2 eggs', '1 cup milk', '60 g unsalted butter', '1 block firm tofu'],
    Cupboard: [
      '1 can (29 oz) diced tomatoes', '1 tsp dried thyme', 'Granulated garlic, to taste', 'salt and pepper', 'freshly ground black pepper',
      '2 tbsp olive oil', '200 g dark chocolate', '1 cup rice', 'chicken stock',
      '2 tbsp pepper', '1 beef bouillon cube', '1 tbsp black peppercorns',
    ],
    'Everything else': ['washing-up liquid'],
  };
  Object.entries(expected).forEach(([name, texts]) => texts.forEach((text) => assert.equal(aisle(text), name, text)));
});

test('the same food from two recipes is listed together', () => {
  const items = [shoppingItem('1 onion', 'Soup'), shoppingItem('2 carrots', 'Soup'), shoppingItem('3 onions', 'Stew')];
  const [[, found]] = byAisle(items);
  assert.equal(Math.abs(found.indexOf(items[0]) - found.indexOf(items[2])), 1);
});

test('adding twice keeps one, and a bought item is needed again', () => {
  const once = addItems([], list('1 onion', '1 onion', '2 eggs'));
  assert.equal(once.length, 2);
  const bought = once.map((item) => ({ ...item, done: true }));
  assert.deepEqual(addItems(bought, list('1 onion')).map((item) => item.done), [false, true]);
  assert.equal(addItems(once, [shoppingItem('1 onion', 'Soup')]).length, 3);
});

test('a sent list has only what is still to buy', () => {
  const [onion, eggs] = list('1 onion', '2 eggs');
  assert.equal(listText([onion, { ...eggs, done: true }]), 'Shopping list\n\nFruit and vegetables:\n- 1 onion');
});

test('nobody has to buy water', () => {
  ['Water', '½ quart (½ L) water', '2 cups warm water', '1½ cups (375 g) Water', 'ice water, as needed'].forEach((text) => assert.ok(isWater(text), text));
  ['1 can water chestnuts', 'coconut water', '1 cup milk or water', 'watermelon'].forEach((text) => assert.ok(!isWater(text), text));
});

test('a damaged stored list is repaired', () => {
  assert.deepEqual(restoreShopping(null), []);
  const item = shoppingItem('1 onion', 'Stew');
  assert.deepEqual(restoreShopping([item, {}, null, { id: 'x', text: 3 }]), [item]);
});
