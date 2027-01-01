import { flushSync } from 'react-dom';

export const prefersStill = () => window.matchMedia('(prefers-reduced-motion: reduce)').matches;

/** Run a state change as a view transition, so shared elements glide into place. */
export function withTransition(update) {
  if (!document.startViewTransition || prefersStill()) {
    update();
    return;
  }
  // `ready` rejects when the browser skips the animation; the change still happens.
  document.startViewTransition(() => flushSync(update)).ready.catch(() => {});
}
