import { prefersStill } from './motion';

const FIRST_VISIT_MS = 1700; // long enough to read, counted from opening the page
const FONT_WAIT_MS = 2500;
const MOVE_MS = 620;
const SEEN_KEY = 'ragcipe:welcomed';

const wait = (ms) => new Promise((resolve) => {
  setTimeout(resolve, ms);
});

/** True the first time the site is opened in this tab. */
function isFirstVisit() {
  try {
    const seen = sessionStorage.getItem(SEEN_KEY);
    sessionStorage.setItem(SEEN_KEY, 'yes');
    return !seen;
  } catch {
    return false;
  }
}

/** Move the loading pan onto the kitchen's pan. False if there is none to land on. */
function moveOntoPan(splashPan) {
  const pan = document.querySelector('.pan__art');
  if (!pan || prefersStill()) return false;
  const from = splashPan.getBoundingClientRect();
  const to = pan.getBoundingClientRect();
  const x = to.left + to.width / 2 - (from.left + from.width / 2);
  const y = to.top + to.height / 2 - (from.top + from.height / 2);
  splashPan.animate(
    [{ transform: 'none' }, { transform: `translate(${x}px, ${y}px) scale(${to.width / from.width})` }],
    { duration: MOVE_MS, easing: 'cubic-bezier(0.3, 1.1, 0.35, 1)', fill: 'forwards' },
  );
  return true;
}

let started = false;

/** Take away the loading screen in index.html once the page behind it is ready. */
export async function leaveSplash() {
  const splash = document.getElementById('splash');
  if (!splash || started) return;
  started = true;
  const pause = isFirstVisit() ? FIRST_VISIT_MS - performance.now() : 0;
  await Promise.all([
    wait(Math.max(0, pause)),
    Promise.race([document.fonts.ready, wait(FONT_WAIT_MS)]),
  ]);
  splash.dataset.leaving = moveOntoPan(splash.querySelector('svg')) ? 'onto-pan' : 'fade';
  await wait(MOVE_MS);
  splash.remove();
}
