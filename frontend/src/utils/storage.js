import { useEffect, useState } from 'react';

const PREFIX = 'ragcipe:v1:';

function read(key) {
  try {
    return JSON.parse(localStorage.getItem(key));
  } catch {
    return null;
  }
}

/**
 * useState that survives a refresh. `restore` turns the stored value into state.
 * `oldKey` is where an earlier version of the app kept the same value.
 */
export function useStoredState(key, restore, oldKey) {
  const [value, setValue] = useState(() =>
    restore(read(PREFIX + key) ?? (oldKey ? read(oldKey) : null)));

  useEffect(() => {
    try {
      localStorage.setItem(PREFIX + key, JSON.stringify(value));
    } catch {
      // Private browsing or a full disk: keep working without saving.
    }
  }, [key, value]);

  return [value, setValue];
}
