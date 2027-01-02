import assert from 'node:assert/strict';
import test from 'node:test';
import {
  EMPTY_LIST, addItems, byAisle, claimList, editList, isWater, listText, receiveList, restoreList, restoreShopping,
  shoppingItem,
} from '../src/utils/shopping.js';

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

// Two devices and a server that only knows about changes, as in backend/app/services/database.py.
function server(start = []) {
  const rows = new Map(start.map((item) => [item.id, item]));
  return {
    items: () => [...rows.values()].map((item) => ({ ...item })),
    send(changed) {
      Object.entries(changed).forEach(([id, item]) => (item ? rows.set(id, item) : rows.delete(id)));
      return this.items();
    },
  };
}
const sync = (list, shop) => receiveList(list, shop.send(list.pending), list.pending);
const texts = (list) => list.items.map((item) => item.text + (item.done ? ' (done)' : ''));
const tick = (id) => (items) => items.map((item) => (item.id === id ? { ...item, done: true } : item));

test('without an account nothing waits to be sent', () => {
  assert.deepEqual(editList(EMPTY_LIST, (items) => addItems(items, list('1 onion'))).pending, {});
});

test('two devices that change different things both keep them', () => {
  const [onion, eggs, salt] = list('1 onion', '2 eggs', 'salt');
  const shop = server([onion, eggs]);
  const account = { ...EMPTY_LIST, owner: 'ann' };
  let phone = receiveList(account, shop.items(), {});
  let laptop = receiveList(account, shop.items(), {});
  phone = editList(phone, tick(onion.id));
  laptop = editList(laptop, (items) => addItems(items.filter((item) => item.id !== eggs.id), [salt]));
  phone = sync(phone, shop);
  laptop = sync(laptop, shop);
  phone = sync(phone, shop);
  assert.deepEqual(texts(phone), ['1 onion (done)', 'salt']);
  assert.deepEqual(texts(laptop), texts(phone));
  assert.deepEqual([phone.pending, laptop.pending], [{}, {}]);
});

test('a change made while another is being sent is not lost', () => {
  const [onion] = list('1 onion');
  const shop = server();
  const before = editList({ ...EMPTY_LIST, owner: 'ann' }, () => [onion]);
  const answer = shop.send(before.pending);
  const during = editList(before, tick(onion.id)); // ticked before the answer came
  const after = receiveList(during, answer, before.pending);
  assert.deepEqual(texts(after), ['1 onion (done)']);
  assert.equal(after.pending[onion.id].done, true);
  assert.deepEqual(texts(sync(after, shop)), ['1 onion (done)']);
});

test('signing in adds the list of this browser, and keeps what changes meanwhile', () => {
  const [onion, eggs, salt] = list('1 onion', '2 eggs', 'salt');
  const moved = [onion, eggs];
  const during = editList({ ...EMPTY_LIST, items: moved }, () => [onion, salt]);
  const claimed = claimList(during, [salt, onion, eggs].map((item) => ({ ...item })), moved, 'ann');
  assert.deepEqual(texts(claimed), ['salt', '1 onion']);
  assert.deepEqual(claimed.pending, { [eggs.id]: null, [salt.id]: salt });
});

test('the list of another account is not taken over', () => {
  const bens = { items: list('1 onion'), pending: {}, owner: 'ben' };
  assert.deepEqual(claimList(bens, list('salt'), bens.items, 'ann'), {
    items: list('salt'), pending: {}, owner: 'ann',
  });
});

test('a list stored before accounts, or damaged, can be read', () => {
  const [onion] = list('1 onion');
  assert.deepEqual(restoreList([onion]), { items: [onion], pending: {}, owner: '' });
  assert.deepEqual(restoreList(null), EMPTY_LIST);
  const waiting = { items: [onion], owner: 'ann', pending: { a: null, [onion.id]: onion, b: { bad: 1 } } };
  assert.deepEqual(restoreList(waiting).pending, { a: null, [onion.id]: onion });
});
