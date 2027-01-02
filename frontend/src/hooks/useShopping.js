import { useMemo } from 'react';
import { addItems, restoreShopping } from '../utils/shopping';
import { useStoredState } from '../utils/storage';

/** The shopping list, kept in this browser. */
export function useShopping() {
  const [items, setItems] = useStoredState('shopping', restoreShopping);
  return useMemo(() => ({
    items,
    has: (id) => items.some((item) => item.id === id),
    add: (added) => setItems((all) => addItems(all, added)),
    remove: (id) => setItems((all) => all.filter((item) => item.id !== id)),
    tick: (id, done) => setItems((all) => all.map((item) => (item.id === id ? { ...item, done } : item))),
    removeTicked: () => setItems((all) => all.filter((item) => !item.done)),
  }), [items, setItems]);
}
