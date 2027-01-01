import { useEffect, useState } from 'react';
import { Check, Pause, Play, Repeat2, RotateCcw } from 'lucide-react';
import Food from './Food';
import { prefersStill } from '../utils/motion';
import { stepSeconds } from '../utils/recipe';

const clock = (seconds) => {
  const pad = (value) => String(value).padStart(2, '0');
  const hours = Math.floor(seconds / 3600);
  const rest = `${pad(Math.floor((seconds % 3600) / 60))}:${pad(seconds % 60)}`;
  return hours ? `${hours}:${rest}` : rest;
};

function ring(audio) {
  [0, 0.25, 0.5].forEach((delay) => {
    const tone = audio.createOscillator();
    const volume = audio.createGain();
    tone.frequency.value = 880;
    volume.gain.setValueAtTime(0.25, audio.currentTime + delay);
    volume.gain.exponentialRampToValueAtTime(0.001, audio.currentTime + delay + 0.2);
    tone.connect(volume).connect(audio.destination);
    tone.start(audio.currentTime + delay);
    tone.stop(audio.currentTime + delay + 0.2);
  });
}

function Timer({ seconds }) {
  const [left, setLeft] = useState(seconds);
  const [endsAt, setEndsAt] = useState(null);
  const [audio, setAudio] = useState(null);

  useEffect(() => {
    if (!endsAt) return undefined;
    const tick = () => {
      const now = Math.max(0, Math.round((endsAt - Date.now()) / 1000));
      setLeft(now);
      if (!now) {
        setEndsAt(null);
        if (audio) ring(audio);
      }
    };
    const interval = setInterval(tick, 250);
    return () => clearInterval(interval);
  }, [endsAt, audio]);

  const toggle = () => {
    if (endsAt) {
      setEndsAt(null);
      return;
    }
    // Browsers only allow sound that starts from a tap.
    if (!audio && window.AudioContext) setAudio(new AudioContext());
    const from = left || seconds;
    setLeft(from);
    setEndsAt(Date.now() + from * 1000);
  };

  const label = endsAt ? 'Pause timer' : left ? 'Start timer' : 'Restart timer';
  const Icon = endsAt ? Pause : left ? Play : RotateCcw;
  return (
    <div className="timer" data-running={endsAt ? true : undefined} data-done={left ? undefined : true}>
      <button type="button" className="button" onClick={toggle}>
        <Icon size={18} strokeWidth={2.5} aria-hidden="true" /> {label}
      </button>
      <span className="timer__left" role="timer" style={{ '--left': left / seconds }}>{clock(left)}</span>
      <span role="status">{left ? '' : "Time's up"}</span>
    </div>
  );
}

/** The recipe's foods jump for joy when the last step is done. */
function Burst({ foods }) {
  const [pieces] = useState(() =>
    Array.from({ length: 16 }, (_, index) => ({
      name: foods[index % foods.length],
      x: `${(Math.random() - 0.5) * 36}rem`,
      y: `${-8 - Math.random() * 14}rem`,
      turn: `${(Math.random() - 0.5) * 540}deg`,
      delay: `${Math.random() * 0.15}s`,
    })));
  return (
    <div className="burst" aria-hidden="true">
      {pieces.map(({ name, x, y, turn, delay }, index) => (
        <span key={index} style={{ '--x': x, '--y': y, '--turn': turn, '--delay': delay }}>
          <Food name={name} />
        </span>
      ))}
    </div>
  );
}

/**
 * One step at a time: the current step is open, and finished ones are ticked.
 * Steps that differ from `original` are marked as changed for a swap.
 */
export default function Method({ steps, original, foods, note }) {
  const [current, setCurrent] = useState(0);
  const finished = current >= steps.length;

  return (
    <section className="tray method">
      <div className="method__head">
        <h2>Method</h2>
        <p>{finished ? 'All done' : `Step ${current + 1} of ${steps.length}`}</p>
      </div>
      {note}
      <ol>
        {steps.map((step, index) => {
          const state = index < current ? 'done' : index === current ? 'now' : 'next';
          const seconds = stepSeconds(step);
          return (
            <li key={index} className="step" data-state={state}>
              <button
                type="button"
                className="step__text"
                aria-current={state === 'now' ? 'step' : undefined}
                onClick={() => setCurrent(index)}
              >
                <span className="step__number">
                  {state === 'done' ? <Check size={18} strokeWidth={3.5} aria-label="Done" /> : index + 1}
                </span>
                <span>
                  {step}
                  {step === original[index] ? null : (
                    <span className="step__changed">
                      <Repeat2 size={16} strokeWidth={2.5} aria-hidden="true" /> Changed for your swap
                    </span>
                  )}
                </span>
              </button>
              <div className="step__tools" inert={state === 'now' ? undefined : ''}>
                <div>
                  {seconds ? <Timer key={seconds} seconds={seconds} /> : null}
                  <button type="button" className="button button--solid" onClick={() => setCurrent(index + 1)}>
                    {index === steps.length - 1 ? 'Finish' : 'Next step'}
                  </button>
                </div>
              </div>
            </li>
          );
        })}
      </ol>
      {finished ? (
        <div className="method__finished" role="status">
          {prefersStill() || !foods.length ? null : <Burst foods={foods} />}
          <strong>Ready to eat</strong>
          <button type="button" className="text-button" onClick={() => setCurrent(0)}>Start again</button>
        </div>
      ) : null}
    </section>
  );
}
