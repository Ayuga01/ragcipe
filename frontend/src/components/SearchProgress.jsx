import { useEffect, useState } from 'react';
import { describeStep, searchSteps } from '../utils/progress';
import './SearchProgress.css';

const WAITING_AFTER_MS = 4_000;
const SLOW_AFTER_MS = 45_000;

/** Shows which step of the search the server is on. `started` lists the steps begun so far. */
export default function SearchProgress({ started, servings }) {
  const [waiting, setWaiting] = useState(false);
  const [slow, setSlow] = useState(false);
  const awake = started.length > 0;

  useEffect(() => {
    if (awake) {
      const timer = setTimeout(() => setSlow(true), SLOW_AFTER_MS);
      return () => clearTimeout(timer);
    }
    const timer = setTimeout(() => setWaiting(true), WAITING_AFTER_MS);
    return () => clearTimeout(timer);
  }, [awake]);

  const says = awake
    ? describeStep(started, servings)
    : waiting
      ? 'Waiting for the server. It sleeps when nobody is using it and can take two minutes to wake up.'
      : 'Starting the search.';

  return (
    <div className="progress">
      <p role="status">
        {says}
        {slow ? ' This is taking longer than usual.' : null}
      </p>
      <ol className="progress__steps" aria-label="Search steps">
        {searchSteps(started).map(({ id, label, state }) => (
          <li key={id} data-state={state} aria-current={state === 'now' ? 'step' : undefined}>
            <svg viewBox="0 0 24 24" aria-hidden="true">
              <circle cx="12" cy="12" r="10" />
              <path d="m7.5 12.5 3 3 6-6.5" pathLength="1" />
            </svg>
            {label}
            {state === 'done' ? <span className="visually-hidden">, done</span> : null}
          </li>
        ))}
      </ol>
    </div>
  );
}
