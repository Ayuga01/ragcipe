// Signing in with Google, through Supabase. The browser only gets a token that
// says who the visitor is: their data still goes through Ragcipe's own server.

import { loadPart } from './loadPart';

const SUPABASE_URL = import.meta.env.VITE_SUPABASE_URL;
const SUPABASE_KEY = import.meta.env.VITE_SUPABASE_KEY;
const STORE = 'ragcipe:v1:account';
const RETURN_TO = 'ragcipe:return-to';

/** Accounts are hidden until the site has its settings for them. */
export const accountsOn = Boolean(SUPABASE_URL && SUPABASE_KEY);

const query = new URLSearchParams(window.location.search);
/** Google has just sent the visitor back here. */
export const returning = accountsOn && window.location.pathname === '/account'
  && (query.has('code') || query.has('error'));

/** Who is signed in on this browser, even while it is offline. */
export function signedInUser() {
  if (!accountsOn) return null;
  try {
    const { user } = JSON.parse(localStorage.getItem(STORE));
    return { id: user.id, email: user.email };
  } catch {
    return null;
  }
}

let client;
/** The sign-in library, loaded only for those who use an account. */
export function accountClient() {
  client ??= import('@supabase/auth-js').then(({ AuthClient }) => new AuthClient({
    url: `${SUPABASE_URL}/auth/v1`,
    headers: { apikey: SUPABASE_KEY },
    storageKey: STORE,
    flowType: 'pkce',
  }));
  // A failed download can be tried again.
  client.catch(() => { client = undefined; });
  return client;
}

/** Proof of who is asking, for Ragcipe's server. Empty for visitors without an account. */
export async function accountHeaders() {
  if (!signedInUser()) return {};
  const auth = await accountClient();
  const { data } = await auth.getSession();
  // Never fall back to "not signed in": things would be saved in the wrong place.
  if (!data.session) throw new Error("Your account can't be reached. Check your connection and try again.");
  return { Authorization: `Bearer ${data.session.access_token}` };
}

export async function goToGoogle() {
  sessionStorage.setItem(RETURN_TO, window.location.pathname);
  const auth = await loadPart(accountClient);
  const { error } = await auth.signInWithOAuth({
    provider: 'google',
    options: {
      redirectTo: `${window.location.origin}/account`,
      // Shared computers: don't pick an account without asking.
      queryParams: { prompt: 'select_account' },
    },
  });
  if (error) throw error;
}

/** Sign out on this device. Without a connection only the device can forget the account. */
export async function forgetAccount() {
  try {
    await (await accountClient()).signOut({ scope: 'local' });
  } finally {
    localStorage.removeItem(STORE);
  }
}

/** The page the visitor was on before going to Google. */
export function pageBefore() {
  const path = sessionStorage.getItem(RETURN_TO);
  sessionStorage.removeItem(RETURN_TO);
  return path?.startsWith('/') && !path.startsWith('//') ? path : '/account';
}
