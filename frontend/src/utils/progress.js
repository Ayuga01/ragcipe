// The steps of a search, as the server names them.
const STEPS = [
  { id: 'book', label: 'Recipe book', says: () => 'Looking through the recipe book.' },
  { id: 'web', label: 'Web', says: () => 'The book has few matches, so looking on the web too.', optional: true },
  {
    id: 'choose',
    label: 'Your recipes',
    says: (servings) => `Choosing the best ones and setting the amounts for ${servings}.`,
  },
  { id: 'swaps', label: 'Swaps', says: () => 'Finding swaps for what you don’t have.' },
];

/** What to show once the server has started `current`, having started `started` so far. */
export function searchSteps(started) {
  const current = started.at(-1);
  const at = STEPS.findIndex((step) => step.id === current);
  return STEPS
    .map((step, index) => ({
      ...step,
      state: index < at ? 'done' : index === at ? 'now' : 'next',
    }))
    .filter((step) => !step.optional || started.includes(step.id));
}

/** One sentence on the step in progress, or nothing before the first one. */
export function describeStep(started, servings) {
  return STEPS.find((step) => step.id === started.at(-1))?.says(servings);
}

/**
 * Read a search answered as one JSON object per line: { step } as each step
 * starts, then { result } or { error }.
 */
export async function readSearch(response, onStep) {
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let text = '';
  for (;;) {
    const { done, value } = await reader.read();
    text += decoder.decode(value, { stream: !done });
    const lines = text.split('\n');
    text = lines.pop();
    for (const line of lines) {
      if (!line) continue;
      const message = JSON.parse(line);
      if (message.error) throw new Error(message.error);
      if (message.result) return message.result;
      if (message.step) onStep(message.step);
    }
    if (done) throw new Error('the connection closed early. Try again.');
  }
}
