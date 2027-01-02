// Which drawing and colours stand for an ingredient.
// [drawing, main colour, darker colour, tint for backgrounds, words]
const RED = '#ffd8cf';
const ORANGE = '#ffdfb8';
const YELLOW = '#ffeaa3';
const GREEN = '#d3ebc4';
const PURPLE = '#e5d8f3';
const BLUE = '#cfe0fb';
const BROWN = '#f0dcc6';

const FOODS = [
  ['tomato', '#e8432e', '#c42f1f', RED, 'tomato|cherry tomato|tamatar'],
  ['onion', '#e9b15a', '#c98a35', YELLOW, 'onion|yellow onion|shallot|pyaz|pyaaz'],
  ['onion', '#b53a78', '#8d2459', PURPLE, 'red onion'],
  ['onion', '#ffffff', '#b9c3dc', BLUE, 'white onion'],
  ['garlic', '#ffffff', '#b8a9d0', PURPLE, 'garlic|clove|lehsun|lahsun'],
  ['carrot', '#f5872a', '#d4661a', ORANGE, 'carrot|parsnip|gajar'],
  ['potato', '#d9a866', '#b58243', BROWN, 'potato|taro|yam|jicama|aloo|alu'],
  ['potato', '#e07a3c', '#b95a24', ORANGE, 'sweet potato|pumpkin|squash|butternut squash'],
  ['potato', '#a8325f', '#7d2045', PURPLE, 'beet|beetroot|radish|turnip'],
  ['pepper', '#df3a2b', '#b52a1f', RED, 'pepper|bell pepper|red pepper|capsicum|shimla mirch'],
  ['pepper', '#4ba04a', '#357a37', GREEN, 'green pepper|green bell pepper|bitter melon'],
  ['pepper', '#fbc02d', '#dd9c14', YELLOW, 'yellow pepper'],
  ['chili', '#dd3226', '#ae2119', RED, 'chili|chilli|chile|red chili|mirch|mirchi'],
  ['chili', '#4ba04a', '#357a37', GREEN, 'jalapeno|jalapeño|green chili|okra|serrano|bhindi|hari mirch'],
  ['eggplant', '#6b3a8f', '#4f2670', PURPLE, 'eggplant|aubergine|brinjal|baingan'],
  ['cucumber', '#4d9a46', '#367433', GREEN, 'cucumber|zucchini|courgette|pickle|kheera'],
  ['broccoli', '#4a9c48', '#347a35', GREEN, 'broccoli|kale'],
  ['broccoli', '#fbf6e6', '#d9ceae', YELLOW, 'cauliflower|gobi|gobhi'],
  ['leaf', '#3f9a4b', '#2b7537', GREEN, 'spinach|palak|methi|arugula|rocket|bay leaf|leaf|sage'],
  ['lettuce', '#86c04a', '#5f9a30', GREEN, 'lettuce|cabbage|patta gobi|patta gobhi|bok choy|napa cabbage|salad|artichoke|chard|green'],
  ['lettuce', '#8c3f86', '#682a64', PURPLE, 'red cabbage|radicchio'],
  ['herb', '#48a04f', '#2f7a3a', GREEN, 'basil|cilantro|coriander|parsley|mint|dill|thyme|rosemary|oregano|herb|tarragon|dhania|pudina'],
  ['mushroom', '#b9855a', '#93643d', BROWN, 'mushroom|portobello|shiitake'],
  ['corn', '#fdc62f', '#e0a014', YELLOW, 'corn|sweetcorn|maize'],
  ['pod', '#6db544', '#4a8f2c', GREEN, 'pea|green bean|string bean|snap pea|edamame|yardlong bean|matar|mattar'],
  ['stalks', '#a5d06a', '#4f9a3c', GREEN, 'celery|leek|scallion|green onion|spring onion|asparagus|chive|lemongrass|fennel'],
  ['avocado', '#4d7f3a', '#8a5a34', GREEN, 'avocado|guacamole'],
  ['citrus', '#ffd02e', '#ffe583', YELLOW, 'lemon|lemon juice|nimbu'],
  ['citrus', '#7cbf3a', '#c2e58a', GREEN, 'lime|lime juice'],
  ['citrus', '#f98e2b', '#ffc27a', ORANGE, 'orange|grapefruit|tangerine|orange juice'],
  ['apple', '#df3a3a', '#b72a30', RED, 'apple|cranberry|cherry|pomegranate'],
  ['apple', '#a9c93f', '#84a52a', GREEN, 'pear|kiwi|green apple'],
  ['apple', '#f79a3e', '#dd7a22', ORANGE, 'peach|mango|apricot|papaya|nectarine|pineapple|aam'],
  ['strawberry', '#e23b45', '#b9262f', RED, 'strawberry|raspberry'],
  ['berries', '#4a66c4', '#33499c', BLUE, 'blueberry|blackberry|berry'],
  ['berries', '#3f4f2c', '#2a361c', GREEN, 'olive|black olive|caper|raisin|date|plum|fig'],
  ['berries', '#8450a8', '#643685', PURPLE, 'grape'],
  ['banana', '#fdd03b', '#dba51c', YELLOW, 'banana|plantain|kela'],
  ['egg', '#ffffff', '#c3cfe6', YELLOW, 'egg|egg yolk|egg white|omelette|anda'],
  ['cheese', '#fbbf35', '#e09c17', YELLOW, 'cheese|cheddar|parmesan|gouda|gruyere|swiss cheese|parmesan cheese'],
  ['block', '#ffffff', '#c9d3e8', BLUE, 'tofu|feta|mozzarella|paneer|feta cheese|mozzarella cheese|goat cheese|cream cheese|ricotta|ricotta cheese'],
  ['block', '#ffdc5e', '#e6b62c', YELLOW, 'butter|margarine|ghee|shortening|makhan'],
  ['block', '#6b4026', '#4b2a16', BROWN, 'chocolate|cocoa'],
  ['carton', '#ffffff', '#3f6fd6', BLUE, 'milk|buttermilk|almond milk|soy milk|half and half|doodh'],
  ['tub', '#ffffff', '#3f6fd6', BLUE, 'yogurt|yoghurt|curd|dahi|cream|sour cream|creme fraiche|heavy cream|whipping cream'],
  ['drumstick', '#d98a45', '#b56a2b', ORANGE, 'chicken|turkey|duck|chicken breast|chicken thigh|murgh'],
  ['steak', '#cf4a47', '#a93336', RED, 'beef|steak|lamb|pork|ham|bacon|sausage|meat|veal|salami|prosciutto|chorizo'],
  ['fish', '#6ea0d8', '#4a7bb5', BLUE, 'fish|tuna|cod|tilapia|sardine|anchovy|halibut|mackerel'],
  ['fish', '#f58d6c', '#d76d4c', RED, 'salmon|trout'],
  ['shrimp', '#f78e6b', '#dc6a48', RED, 'shrimp|prawn|crab|lobster|scallop|mussel|clam'],
  ['bread', '#f2cf95', '#c08542', BROWN, 'bread|bun|toast|bagel|baguette|breadcrumb|bread crumb|cracker|roll'],
  ['round', '#f4d596', '#d3a355', YELLOW, 'tortilla|pita|naan|pancake|wrap|roti'],
  ['pasta', '#fbd267', '#dfa930', YELLOW, 'pasta|spaghetti|noodle|macaroni|penne|linguine|fettuccine|ravioli|lasagna|lasagna noodle|vermicelli'],
  ['bowl', '#ffffff', '#c6d1e8', BLUE, 'rice|chawal|quinoa|couscous|oat|barley|brown rice|risotto'],
  ['bowl', '#8a4b36', '#67331f', BROWN, 'bean|black bean|kidney bean|pinto bean|lentil|dal|daal|rajma'],
  ['bowl', '#eac07a', '#c89a50', YELLOW, 'chickpea|garbanzo bean|white bean|hummus|cannellini bean|garbanzo|chana|chole'],
  ['bowl', '#e36a3a', '#bd4d22', ORANGE, 'soup|stock|broth|chicken broth|vegetable broth|chicken stock|salsa|curry'],
  ['bowl', '#a9d3f2', '#7db3dc', BLUE, 'water'],
  ['sack', '#ffffff', '#c6cfe2', BLUE, 'flour|sugar|salt|cornstarch|baking powder|baking soda|corn starch|yeast|powdered sugar|maida|atta|besan|suji|cheeni'],
  ['sack', '#c98e56', '#a26c38', BROWN, 'brown sugar'],
  ['bottle', '#e9b92f', '#4a8b3a', YELLOW, 'oil|olive oil|vegetable oil|sesame oil|canola oil'],
  ['bottle', '#4a2c22', '#d8402c', BROWN, 'soy sauce|worcestershire sauce|fish sauce|balsamic vinegar|vanilla|vanilla extract'],
  ['bottle', '#8d2744', '#d9b45a', PURPLE, 'wine|vinegar|red wine|red wine vinegar|sherry'],
  ['jar', '#e2452f', '#ffffff', RED, 'tomato sauce|tomato paste|ketchup|sauce|paprika|cayenne|chili powder|jam|hot sauce|marinara'],
  ['jar', '#f2a71f', '#ffffff', YELLOW, 'honey|mustard|turmeric|haldi|curry powder|maple syrup|syrup|peanut butter'],
  ['jar', '#8a5f3d', '#ffffff', BROWN, 'cumin|jeera|cinnamon|nutmeg|black pepper|garlic powder|onion powder|powder|seasoning|spice|garam masala|dash of pepper|coffee|tea'],
  ['jar', '#f4ecd2', '#ffffff', YELLOW, 'mayonnaise|mayo|tahini|coconut milk|dressing'],
  ['nut', '#d9a25a', '#b27c38', BROWN, 'peanut|groundnut|nut|walnut|almond|cashew|kaju|badam|pecan|pine nut|pistachio|sunflower seed|sesame seed|seed|coconut'],
  ['ginger', '#dcb06c', '#b88843', BROWN, 'ginger|galangal|ginger root|adrak'],
];

const BY_WORD = new Map(
  FOODS.flatMap(([drawing, main, dark, tint, words]) => {
    const look = { drawing, main, dark, tint, key: drawing + main };
    return words.split('|').map((word) => [word, look]);
  }),
);

const SPARE = ['#e36a3a', '#6db544', '#8450a8', '#fbbf35', '#4a66c4'];

const singular = (word) =>
  word.replace(/ies$/, 'y').replace(/(o|sh|ch|x)es$/, '$1').replace(/leaves$/, 'leaf').replace(/([^s])s$/, '$1');

const cache = new Map();

/** The drawing for an ingredient name or a whole recipe line. */
export function foodLook(name) {
  let look = cache.get(name);
  if (look) return look;
  const words = name.toLowerCase().split(/[^a-zà-ÿ]+/).filter(Boolean).map(singular);
  // Longest phrase first, and the last one in the text: "red onion", not "onion".
  for (let size = 3; size && !look; size -= 1) {
    for (let start = words.length - size; start >= 0 && !look; start -= 1) {
      look = BY_WORD.get(words.slice(start, start + size).join(' '));
    }
  }
  if (!look) {
    const main = SPARE[[...name].reduce((sum, char) => sum + char.charCodeAt(0), 0) % SPARE.length];
    look = { drawing: 'jar', main, dark: '#ffffff', tint: BLUE, key: `jar${main}`, unknown: true };
  }
  cache.set(name, look);
  return look;
}

/** The colour behind a plate: the main food in the recipe's name, or its first ingredient. */
export function recipeTint(recipe) {
  const named = foodLook(recipe.title.split(/ with | and |,/i)[0]);
  return (named.unknown ? foodLook(recipe.ingredients[0] || '') : named).tint;
}

export const SHELVES = [
  ['Vegetables', ['onion', 'garlic', 'tomato', 'potato', 'carrot', 'bell pepper', 'spinach', 'broccoli', 'mushroom', 'cucumber', 'eggplant', 'cabbage', 'corn', 'green beans', 'celery', 'avocado']],
  ['Protein', ['egg', 'chicken', 'beef', 'fish', 'shrimp', 'tofu', 'beans', 'chickpeas', 'salmon', 'pork', 'lentils', 'peanuts']],
  ['Dairy', ['milk', 'butter', 'cheese', 'yogurt', 'cream', 'mozzarella', 'parmesan', 'paneer']],
  ['Cupboard', ['rice', 'pasta', 'bread', 'flour', 'noodles', 'tortillas', 'sugar', 'stock', 'oats', 'coconut milk', 'honey', 'chocolate']],
  ['Flavour', ['olive oil', 'lemon', 'lime', 'ginger', 'chili', 'basil', 'cilantro', 'soy sauce', 'cumin', 'paprika', 'mustard', 'vinegar']],
  ['Fruit', ['apple', 'banana', 'orange', 'strawberries', 'blueberries', 'mango', 'grapes', 'pear']],
];
