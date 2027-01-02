// Parts of the site are downloaded when they are needed. Each release replaces
// those files, so a tab that was open before it asks for files that are gone.

const RELOADED = 'ragcipe:reloaded';
const ONCE_IN_MS = 60_000;
const ANSWER_WITHIN_MS = 5_000;

/** Reload to get the newest release. False if that was just tried, or there is no connection. */
async function reload() {
  try {
    if (Date.now() - Number(sessionStorage.getItem(RELOADED)) < ONCE_IN_MS) return false;
    // Offline, a reload would take away the page that is still working.
    const site = await fetch('/', { method: 'HEAD', cache: 'no-store', signal: AbortSignal.timeout(ANSWER_WITHIN_MS) });
    if (!site.ok) return false;
    sessionStorage.setItem(RELOADED, Date.now());
  } catch {
    return false;
  }
  window.location.reload();
  return true;
}

let reloading = null;

/** Run `get`, an import. If its file is gone, reload the site, which opens the same address. */
export async function loadPart(get) {
  try {
    return await get();
  } catch (err) {
    // Several parts can fail together, but the site reloads once.
    reloading ??= reload().finally(() => { reloading = null; });
    if (await reloading) return new Promise(() => {}); // this page is about to go
    throw err;
  }
}
