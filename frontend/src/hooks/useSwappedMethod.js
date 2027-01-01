import { useEffect, useState } from 'react';
import { api } from '../utils/api';

const STORE = 'ragcipe:v1:methods';
const KEEP = 30;

function readStore() {
  try {
    return JSON.parse(localStorage.getItem(STORE)) || {};
  } catch {
    return {};
  }
}

function remember(key, result) {
  try {
    const entries = Object.entries({ ...readStore(), [key]: result });
    localStorage.setItem(STORE, JSON.stringify(Object.fromEntries(entries.slice(-KEEP))));
  } catch {
    // Private browsing or a full disk: it is asked for again next time.
  }
}

/**
 * The steps rewritten for the swaps in use. `swaps` is [{ ingredient, substitute }].
 * Each set of swaps is only asked for once, as every rewrite costs money.
 */
export function useSwappedMethod(id, recipe, swaps, profile) {
  const key = swaps.length ? JSON.stringify([id, swaps]) : '';
  const [results, setResults] = useState(readStore);
  const [failure, setFailure] = useState(null);
  const result = key ? results[key] : undefined;
  const failed = Boolean(key) && failure?.key === key;
  const waiting = Boolean(key) && !result && !failed;

  useEffect(() => {
    if (!waiting) return undefined;
    // A short pause, so that several quick swaps are sent together.
    const timer = setTimeout(async () => {
      try {
        const answer = await api.adaptMethod(recipe, JSON.parse(key)[1], profile);
        remember(key, answer);
        setResults((all) => ({ ...all, [key]: answer }));
      } catch (err) {
        setFailure({
          key,
          message: err instanceof TypeError ? "The server can't be reached." : err.message,
        });
      }
    }, 700);
    return () => clearTimeout(timer);
  }, [waiting, key, recipe, profile]);

  return { result, waiting, error: failed ? failure.message : '', retry: () => setFailure(null) };
}
