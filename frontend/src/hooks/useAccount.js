import { useCallback, useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  accountClient, accountsOn, forgetAccount, goToGoogle, pageBefore, returning, signedInUser,
} from '../utils/account';

const FAILED = "Signing in didn't finish. Try again.";

/** The signed-in visitor as { id, email }, or null, and ways to sign in and out. */
export function useAccount() {
  const navigate = useNavigate();
  const [user, setUser] = useState(signedInUser);
  const [arriving, setArriving] = useState(returning);
  const [leaving, setLeaving] = useState(false);
  const [error, setError] = useState('');
  const go = useRef(navigate);
  go.current = navigate;

  const signedIn = Boolean(user);
  useEffect(() => {
    if (!signedIn && !arriving) return undefined;
    let stop = () => {};
    let gone = false;
    (async () => {
      let failed = false;
      try {
        const auth = await accountClient();
        if (gone) return;
        // Keeps the same object unless somebody else signed in, so nothing reloads for no reason.
        const { data } = auth.onAuthStateChange(() => setUser((old) => {
          const now = signedInUser();
          return old?.id === now?.id ? old : now;
        }));
        stop = () => data.subscription.unsubscribe();
        failed = Boolean((await auth.initialize()).error);
      } catch {
        failed = true;
      }
      if (gone || !arriving) return;
      const now = signedInUser();
      if (failed && !now) setError(FAILED);
      setUser(now);
      setArriving(false);
      go.current(pageBefore(), { replace: true });
    })();
    return () => { gone = true; stop(); };
  }, [signedIn, arriving]);

  const signIn = useCallback(async () => {
    setError('');
    setLeaving(true);
    try {
      await goToGoogle();
    } catch {
      setError(FAILED);
      setLeaving(false);
    }
  }, []);

  // The back button can show this page again exactly as it was left.
  useEffect(() => {
    const back = () => setLeaving(false);
    window.addEventListener('pageshow', back);
    return () => window.removeEventListener('pageshow', back);
  }, []);

  /** Sign out on this device. `reason` tells the visitor why, if they didn't ask for it. */
  const signOut = useCallback(async (reason = '') => {
    await forgetAccount();
    setUser(null);
    setError(reason);
  }, []);

  return { on: accountsOn, user, busy: arriving || leaving, error, signIn, signOut };
}
