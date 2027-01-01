import { useEffect, useState } from 'react';
import { api } from '../utils/api';

// Requests on their way, so going back and forth doesn't pay for one twice.
const asked = new Map();

/**
 * Finds swaps when a recipe is opened for the first time. `onFound` keeps them
 * with the recipe. Searching for them earlier would cost money for every recipe
 * that is never opened.
 */
export function useSwaps(recipe, ingredients, profile, onFound) {
  const [failure, setFailure] = useState('');
  const needed = Boolean(onFound) && !recipe.swapsFound
    && !recipe.substitutions?.length && recipe.missing_ingredients?.length > 0;
  const waiting = needed && !failure;

  useEffect(() => {
    if (!waiting) return;
    if (!asked.has(recipe.id)) {
      asked.set(recipe.id, api.findSwaps(recipe, ingredients, profile).finally(() => asked.delete(recipe.id)));
    }
    asked.get(recipe.id).then(
      (answer) => onFound(answer.substitutions),
      (err) => setFailure(err instanceof TypeError ? "The server can't be reached." : err.message),
    );
    // Only the recipe matters: changing the pan later must not ask again.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [waiting, recipe.id]);

  return { waiting, error: needed ? failure : '', retry: () => setFailure('') };
}
