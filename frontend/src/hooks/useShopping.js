import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { api } from '../utils/api';
import { getSessionId } from '../utils/session';
import {
  EMPTY_LIST, addItems, claimList, editList, receiveList, restoreList,
} from '../utils/shopping';
import { useStoredState } from '../utils/storage';

// The server takes no more than this in one request.
const MOST_AT_ONCE = 100;
const MOST_CLAIMED = 500;

/**
 * The shopping list. It is kept in this browser, so it works in a shop without
 * a signal. With an account it is also kept in step with the server.
 * `settled` says that what this browser held has been moved to the account.
 */
export function useShopping({ user, signOut }) {
  const [list, setList] = useStoredState('shopping', restoreList);
  const [failure, setFailure] = useState(null); // a new object each time, so that each one is retried
  const userId = user?.id || '';
  const now = useRef();
  now.current = { list, userId };
  const running = useRef(null);

  const sync = useCallback(() => {
    const step = async () => {
      const { list: before, userId: owner } = now.current;
      if (!owner) return;
      const still = (next) => setList((current) => (now.current.userId === owner ? next(current) : current));
      if (before.owner !== owner) {
        // A list left by another account is not this one's to take.
        const moved = before.owner ? before.items : before.items.slice(0, MOST_CLAIMED);
        const { items } = await api.claimBrowser(getSessionId(), before.owner ? [] : moved);
        still((current) => claimList(current, items, moved, owner));
      } else {
        const sent = Object.fromEntries(Object.entries(before.pending).slice(0, MOST_AT_ONCE));
        const { items } = Object.keys(sent).length ? await api.changeShopping(sent) : await api.getShopping();
        still((current) => (current.owner === owner ? receiveList(current, items, sent) : current));
      }
    };
    running.current ??= step()
      .then(() => setFailure(null), (err) => {
        if (err.status === 401) return signOut(err.message);
        setFailure({ message: err instanceof TypeError ? "The server can't be reached." : err.message });
        return undefined;
      })
      .finally(() => { running.current = null; });
    return running.current;
  }, [setList, signOut]);

  /** Send every change that is waiting. Answers whether the server has them all. */
  const flush = useCallback(async () => {
    const waits = () => Object.keys(now.current.list.pending).length > 0;
    // One that is already running may have started before the latest change.
    for (let tries = 0; waits() && tries < 5; tries += 1) {
      await sync();
      await new Promise((done) => { setTimeout(done, 50); }); // let the answer reach the list
    }
    return !waits();
  }, [sync]);

  // Signed out: the list is in the account, and not for the next person here.
  useEffect(() => {
    if (!userId && list.owner) setList(EMPTY_LIST);
  }, [userId, list.owner, setList]);

  const settled = !userId || list.owner === userId;
  const waiting = Object.keys(list.pending).length > 0;
  useEffect(() => {
    if (!userId) return undefined;
    // A short pause, so that quick ticks are sent together, and a longer one after a failure.
    const timer = waiting || !settled ? setTimeout(sync, failure ? 15000 : settled ? 600 : 0) : null;
    return () => clearTimeout(timer);
  }, [userId, settled, waiting, list.pending, failure, sync]);

  // Another device may have changed it while this one wasn't looking.
  useEffect(() => {
    if (!userId) return undefined;
    const look = () => { if (document.visibilityState === 'visible') sync(); };
    look();
    document.addEventListener('visibilitychange', look);
    window.addEventListener('online', sync);
    return () => {
      document.removeEventListener('visibilitychange', look);
      window.removeEventListener('online', sync);
    };
  }, [userId, sync]);

  const error = failure?.message || '';
  return useMemo(() => {
    const edit = (update) => setList((all) => editList(all, update));
    return {
      items: list.items,
      error,
      settled,
      sync,
      flush,
      has: (id) => list.items.some((item) => item.id === id),
      add: (added) => edit((items) => addItems(items, added)),
      remove: (id) => edit((items) => items.filter((item) => item.id !== id)),
      tick: (id, done) => edit((items) => items.map((item) => (item.id === id ? { ...item, done } : item))),
      removeTicked: () => edit((items) => items.filter((item) => !item.done)),
    };
  }, [list.items, error, settled, sync, flush, setList]);
}
