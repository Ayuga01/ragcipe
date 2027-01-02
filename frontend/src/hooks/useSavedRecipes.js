import { useCallback, useEffect, useState } from 'react';
import { api } from '../utils/api';
import { getSessionId } from '../utils/session';

/**
 * The account's saved recipes, or this browser's, newest first, as [{ id, recipe }].
 * `items` is null until they are here. `problem` says why they aren't, and `retry` tries again.
 */
export function useSavedRecipes({ account, shopping }) {
  const [items, setItems] = useState(null);
  const [error, setError] = useState('');

  const load = useCallback(async () => {
    setError('');
    try {
      const rows = await api.getSavedRecipes(getSessionId());
      setItems(rows.map((row) => ({ id: row.id, recipe: row.recipe_data })));
    } catch (err) {
      setError(err.message);
    }
  }, []);

  // After signing in, this browser's recipes move to the account before it is read.
  const { settled } = shopping;
  const userId = account.user?.id;
  useEffect(() => {
    setItems(null);
    if (settled && !account.busy) load();
  }, [load, settled, userId, account.busy]);

  return {
    items, setItems, problem: error || (settled ? '' : shopping.error), retry: settled ? load : shopping.sync,
  };
}
