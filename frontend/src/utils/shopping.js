import { foodLook } from './foods.js';

const PRODUCE = 'Fruit and vegetables';
const MEAT = 'Meat and fish';
const CHILLED = 'Dairy, eggs and tofu';
const CUPBOARD = 'Cupboard';
const OTHER = 'Everything else';
const AISLES = [PRODUCE, MEAT, CHILLED, CUPBOARD, OTHER];

// Drawings not named here are fruit or vegetables.
const AISLE_OF = {
  drumstick: MEAT, steak: MEAT, fish: MEAT, shrimp: MEAT,
  egg: CHILLED, cheese: CHILLED, block: CHILLED, carton: CHILLED, tub: CHILLED,
  bread: CUPBOARD, round: CUPBOARD, pasta: CUPBOARD, bowl: CUPBOARD, sack: CUPBOARD,
  bottle: CUPBOARD, jar: CUPBOARD, nut: CUPBOARD,
};
// Tinned tomatoes, dried thyme, and the pepper that comes with salt.
const KEPT_DRY = /\b(cans?|canned|tins?|tinned|jars?|dried|powder(ed)?|granulated|ground|salt|peppercorns?|(black|white) pepper)\b/i;

// Foods whose drawing belongs to another aisle, and pepper that is a spice, not a vegetable.
const ALWAYS_DRY = /\b(chocolate|cocoa|bouillon|stock cubes?|corn ?meal)\b|^pepper\b|\b(tsp|tbsp|teaspoons?|tablespoons?|pinch|dash)\b.*\bpepper$/i;

function aisleOf(text) {
  if (ALWAYS_DRY.test(text)) return CUPBOARD;
  const { drawing, unknown } = foodLook(text);
  const aisle = unknown ? OTHER : AISLE_OF[drawing] || PRODUCE;
  return [PRODUCE, OTHER].includes(aisle) && KEPT_DRY.test(text) ? CUPBOARD : aisle;
}

/** The list in the order of a shop: [[aisle, items]], with the same foods side by side. */
export function byAisle(items) {
  const look = (item) => foodLook(item.text).key;
  return AISLES
    .map((aisle) => [
      aisle,
      items.filter((item) => aisleOf(item.text) === aisle).sort((a, b) => look(a).localeCompare(look(b))),
    ])
    .filter(([, found]) => found.length);
}

/** One thing to buy. `from` is the recipe's title, or '' if it was typed in. */
export function shoppingItem(line, recipe = '') {
  // The server takes no more than this.
  const text = line.trim().slice(0, 300).trim();
  const from = recipe.slice(0, 200);
  return { id: JSON.stringify([from, text.toLowerCase()]), text, from, done: false };
}

/** The list with `added` on it. Something already bought goes back to being needed. */
export function addItems(items, added) {
  const ids = new Set(added.map((item) => item.id));
  const known = new Set(items.map((item) => item.id));
  const fresh = new Map(added.filter((item) => item.text && !known.has(item.id)).map((item) => [item.id, item]));
  return [
    ...items.map((item) => (ids.has(item.id) && item.done ? { ...item, done: false } : item)),
    ...fresh.values(),
  ];
}

/** What is still to buy, as a message to send. */
export function listText(items) {
  return [
    'Shopping list',
    ...byAisle(items.filter((item) => !item.done)).map(([aisle, found]) =>
      [`${aisle}:`, ...found.map((item) => `- ${item.text}`)].join('\n')),
  ].join('\n\n');
}

const WATER_WORDS = /\b(tap|warm|hot|cold|boiling|boiled|lukewarm|tepid|iced?|cups?|tbsp|tsp|tablespoons?|teaspoons?|quarts?|pints?|lit(er|re)s?|fl|oz|ounces?|ml|l|k?g|gallons?|bowls?|us|of|or|as|needed|about|plus|more|to|for)\b/g;

/** Plain water, which recipes list but nobody buys. */
export const isWater = (text) =>
  text.toLowerCase().replace(WATER_WORDS, ' ').replace(/[^a-z]+/g, ' ').trim() === 'water';

export const restoreShopping = (stored) => (Array.isArray(stored) ? stored : [])
  .filter((item) => typeof item?.id === 'string' && typeof item.text === 'string' && item.text)
  .map(({ id, text, from, done }) => ({ id, text, from: typeof from === 'string' ? from : '', done: Boolean(done) }));

// With an account, the list is kept as { items, pending, owner }. `owner` is the
// account it belongs to, or ''. `pending` maps the ids of items changed here but
// not yet on the server to the item, or to null if it was removed.
export const EMPTY_LIST = { items: [], pending: {}, owner: '' };

export function restoreList(stored) {
  // Before accounts, only the items were stored.
  if (Array.isArray(stored)) return { ...EMPTY_LIST, items: restoreShopping(stored) };
  const pending = Object.entries(stored?.pending || {})
    .map(([id, item]) => [id, item && restoreShopping([item])[0]])
    .filter(([, item]) => item !== undefined);
  return {
    items: restoreShopping(stored?.items),
    pending: Object.fromEntries(pending),
    owner: typeof stored?.owner === 'string' ? stored.owner : '',
  };
}

/** What turns one list into another, in the form of `pending`. */
function changes(before, after) {
  const old = new Map(before.map((item) => [item.id, item]));
  const kept = new Set(after.map((item) => item.id));
  return Object.fromEntries([
    ...before.filter((item) => !kept.has(item.id)).map((item) => [item.id, null]),
    ...after.filter((item) => old.get(item.id) !== item).map((item) => [item.id, item]),
  ]);
}

function withPending(items, pending) {
  const known = new Set(items.map((item) => item.id));
  return [
    ...items.map((item) => (item.id in pending ? pending[item.id] : item)).filter(Boolean),
    ...Object.values(pending).filter((item) => item && !known.has(item.id)),
  ];
}

/** Change the items, remembering what the server has to be told. */
export function editList(list, update) {
  const items = update(list.items);
  const pending = list.owner ? { ...list.pending, ...changes(list.items, items) } : {};
  return { ...list, items, pending };
}

/** The server's answer after `sent` was sent. Anything changed here since then stays. */
export function receiveList(list, items, sent) {
  const pending = Object.fromEntries(
    Object.entries(list.pending).filter(([id, item]) => !(id in sent) || sent[id] !== item),
  );
  return { ...list, pending, items: withPending(items, pending) };
}

/** The account's list, now that the browser's items (`moved`) were added to it. */
export function claimList(list, items, moved, owner) {
  const pending = changes(moved, list.items);
  return { owner, pending, items: withPending(items, pending) };
}
