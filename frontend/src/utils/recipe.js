// Quantities and prep words that say nothing about which ingredient it is.
const NOISE = new Set(
  ('a an and or of to the for in into cup cups c tbsp tablespoon tablespoons tsp teaspoon teaspoons oz ounce ' +
    'ounces lb lbs pound pounds g gram grams kg ml can cans jar pkg package small medium large fresh ' +
    'freshly dried ground chopped diced minced sliced grated shredded melted softened drained rinsed ' +
    'peeled crushed cooked optional taste about more plus cut pieces').split(' '),
);

const singular = (word) =>
  word.replace(/ies$/, 'y').replace(/(o|sh|ch|x)es$/, '$1').replace(/([^s])s$/, '$1');

const keywords = (text) =>
  new Set(
    text.toLowerCase().split(/[^a-zà-ÿ]+/).filter((word) => word && !NOISE.has(word)).map(singular),
  );

/** How alike two descriptions are, from 0 to 1. One must contain all the other's words. */
function likeness(left, right) {
  if (left.trim().toLowerCase() === right.trim().toLowerCase()) return 1;
  const a = keywords(left);
  const b = keywords(right);
  const shared = [...a].filter((word) => b.has(word)).length;
  return shared && shared === Math.min(a.size, b.size) ? shared / Math.max(a.size, b.size) : 0;
}

/** The line that best matches a name, so "butter" finds butter before peanut butter. */
function closestLine(lines, name) {
  let best = null;
  let bestScore = 0;
  lines.forEach((line) => {
    const score = likeness(line.text, name);
    if (score > bestScore) {
      best = line;
      bestScore = score;
    }
  });
  return best;
}

// The model sometimes answers "None available" or "omit it", which is no swap.
const NOT_A_SWAP = /^(none|no|not|nothing|n\/a|omit\w*|skip\w*|leave)\b/i;

/** Each ingredient line, whether the cook is missing it, and what could replace it. */
export function shoppingLines(recipe) {
  const lines = recipe.ingredients.map((text) => ({ text, need: false, swaps: [] }));
  (recipe.missing_ingredients || []).forEach((name) => {
    const line = closestLine(lines, name);
    if (line) line.need = true;
    // Never hide something the cook has to buy, even if no line matches it.
    else lines.push({ text: name, need: true, swaps: [] });
  });
  const needed = lines.filter((line) => line.need);
  (recipe.substitutions || []).forEach((swap) => {
    const name = swap.substitute || swap.name || '';
    const line = swap.original && name && !NOT_A_SWAP.test(name.trim()) ? closestLine(needed, swap.original) : null;
    const repeated = line?.swaps.some((other) => (other.substitute || other.name) === name);
    if (line && !repeated && line.swaps.length < 2) line.swaps.push(swap);
  });
  return lines;
}

/**
 * The recipe as it is cooked with swaps. `swaps` is [{ ingredient, substitute }],
 * and `method` the rewritten { amounts, instructions }, or nothing if the steps
 * could not be rewritten.
 */
export function withSwaps(recipe, swaps, method) {
  if (!swaps.length) return recipe;
  const texts = new Map(
    swaps.map(({ ingredient, substitute }, index) => [ingredient, method?.amounts[index] || substitute]),
  );
  // A needed food that matched no ingredient line has a line of its own.
  const unlisted = swaps.filter(({ ingredient }) => !recipe.ingredients.includes(ingredient));
  return {
    ...recipe,
    ingredients: [
      ...recipe.ingredients.map((text) => texts.get(text) || text),
      ...unlisted.map(({ ingredient }) => texts.get(ingredient)),
    ],
    instructions: method?.instructions || recipe.instructions,
    // Otherwise the old food would be listed again as something to buy.
    missing_ingredients: shoppingLines(recipe)
      .filter((line) => line.need && !texts.has(line.text))
      .map((line) => line.text),
    substitutions: [],
    note: [
      recipe.note,
      `${method ? 'Swapped' : 'The steps still name the original foods. Use'}: ${
        swaps.map(({ ingredient, substitute }) => `${substitute} in place of ${ingredient}`).join('; ')}.`,
    ].filter(Boolean).join(' '),
  };
}

/** The site a web recipe was found on, such as "seriouseats.com", or nothing if it has no safe link. */
export function recipeSite(recipe) {
  if (recipe.source !== 'web' || !URL.canParse(recipe.source_url)) return undefined;
  const { protocol, hostname } = new URL(recipe.source_url);
  return ['https:', 'http:'].includes(protocol) ? hostname.replace(/^www\./, '') : undefined;
}

/** Repair titles such as "Rosie'S Pesto" from the recipe data. */
export const recipeTitle = (recipe) => recipe.title.replace(/(['’])S\b/g, '$1s').replaceAll("'", '’');

const lowerFirst = (text) => text.charAt(0).toLowerCase() + text.slice(1);

/** "30 minutes, easy, serves 4" */
export function recipeFacts(recipe) {
  return [
    recipe.cook_time && recipe.cook_time !== 'Unknown' ? recipe.cook_time : null,
    recipe.difficulty ? lowerFirst(recipe.difficulty) : null,
    recipe.servings ? `serves\u00a0${recipe.servings}` : null,
  ].filter(Boolean).join(', ');
}

/** "Italian, vegetarian, from the recipe book" */
export function recipeOrigin(recipe) {
  const cuisine = recipe.cuisine?.replaceAll('_', ' ');
  const text = [
    cuisine && cuisine.toLowerCase() !== 'other' ? cuisine : null,
    ...(recipe.dietary_tags || []).filter((tag) => tag !== 'non-vegetarian'),
    recipe.source === 'web' ? 'from the web' : 'from the recipe book',
  ].filter(Boolean).join(', ');
  return text.charAt(0).toUpperCase() + text.slice(1);
}

/** Total minutes in "1 hour 15 minutes", or Infinity when unknown. */
export function cookMinutes(recipe) {
  const text = recipe.cook_time || '';
  const hours = text.match(/([\d.]+)\s*h/i);
  const minutes = text.match(/(\d+)\s*m/i);
  return (hours ? hours[1] * 60 : 0) + (minutes ? Number(minutes[1]) : 0) || Infinity;
}

const NUMBER_WORDS = {
  one: 1, two: 2, three: 3, four: 4, five: 5, six: 6, seven: 7, eight: 8, nine: 9, ten: 10,
  twelve: 12, fifteen: 15, twenty: 20, thirty: 30, forty: 40, sixty: 60,
};
const AMOUNT = `\\d+|${Object.keys(NUMBER_WORDS).join('|')}`;
const TIME = new RegExp(
  `\\b(${AMOUNT})(?:\\s*(?:-|–|to|or)\\s*(?:${AMOUNT}))?\\s*(?:more\\s+)?(hours?|hrs?|minutes?|mins?)\\b`,
  'i',
);

/** The first waiting time in a step, in seconds: "bake 30 to 35 minutes" gives 1800. */
export function stepSeconds(step) {
  const match = step.match(TIME);
  if (!match) return 0;
  const amount = Number(match[1]) || NUMBER_WORDS[match[1].toLowerCase()];
  return amount * (/^h/i.test(match[2]) ? 3600 : 60);
}
