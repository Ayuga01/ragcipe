import { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react';
import Food from './Food';
import { prefersStill } from '../utils/motion';
import { createPan } from '../utils/panPhysics';
import './Pan.css';

const FLAMES = Array.from({ length: 30 }, (_, index) => index * 12);
const TAP_DISTANCE = 6;

const PAN_ART = (
  <svg className="pan__art" viewBox="0 0 400 400" aria-hidden="true">
    <g className="pan__flames">
      {FLAMES.map((angle, index) => (
        <g key={angle} transform={`rotate(${angle} 200 200)`}>
          <path
            className="pan__flame"
            style={{ '--beat': `${(index % 5) * -0.13}s` }}
            d="M203 1c-1 11 11 16 11 31a14 14 0 0 1-28 0c0-9 5-12 6-19 2 2 3 4 4 7 5-5 7-11 7-19Z"
          />
        </g>
      ))}
    </g>
    <g fill="none" stroke="#1d3a92" strokeWidth="13" strokeLinecap="round">
      <path d="M36 158C6 158 6 242 36 242M364 158c30 0 30 84 0 84" />
    </g>
    <circle cx="200" cy="200" r="174" fill="#1d3a92" />
    <circle cx="200" cy="200" r="165" fill="#3a63cf" />
    <circle cx="200" cy="200" r="158" fill="#dbe7fb" />
    <circle cx="200" cy="205" r="151" fill="#f7faff" />
  </svg>
);

/** The pan: foods land in it, bump into each other, and can be thrown about. */
export default function Pan({ ingredients, launchRef, cooking, onRemove, onDropFood, controlRef, children }) {
  const [pan] = useState(createPan);
  const listRef = useRef(null);
  const itemsRef = useRef(new Map());
  const frameRef = useRef(0);
  const cookingRef = useRef(cooking);
  const dragRef = useRef(null);

  const paint = useCallback(() => {
    pan.bodies.forEach((body, name) => {
      const item = itemsRef.current.get(name);
      if (!item) return;
      const waiting = body.flight && body.flight.t < 0;
      item.style.visibility = waiting ? 'hidden' : '';
      item.style.width = `${body.r * 2}px`;
      item.style.height = `${body.r * 2}px`;
      item.style.transform =
        `translate(${body.x - body.r}px, ${body.y - body.r - body.z * 0.35}px) scale(${1 + body.z / 340})`;
      item.style.setProperty('--z', body.z);
      item.style.setProperty('--shade', body.flight ? 0 : Math.max(0, 1 - body.z / 220));
      item.style.zIndex = body.z > 4 || body.held ? 2 : 1;
      item.querySelector('svg').style.rotate = `${body.angle}deg`;
    });
  }, [pan]);

  const wake = useCallback(() => {
    if (frameRef.current) return;
    let last = performance.now();
    const tick = (now) => {
      const stir = cookingRef.current && !prefersStill();
      // Small fixed steps keep the motion the same speed on slow screens.
      let left = Math.min((now - last) / 1000, 0.06);
      let moving;
      do {
        moving = pan.step(Math.min(left, 1 / 60), stir);
        left -= 1 / 60;
      } while (left > 0.002);
      last = now;
      paint();
      frameRef.current = moving ? requestAnimationFrame(tick) : 0;
    };
    frameRef.current = requestAnimationFrame(tick);
  }, [pan, paint]);

  const centre = () => {
    const box = listRef.current.getBoundingClientRect();
    return { x: box.left + box.width / 2, y: box.top + box.height / 2 };
  };

  // Keep the physics in step with the size of the pan on screen.
  useLayoutEffect(() => {
    const list = listRef.current;
    const measure = () => {
      pan.resize(list.clientWidth / 2);
      wake();
    };
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(list);
    return () => {
      observer.disconnect();
      cancelAnimationFrame(frameRef.current);
      frameRef.current = 0;
    };
  }, [pan, wake]);

  // Throw in what was added and forget what was taken out.
  useLayoutEffect(() => {
    const names = new Set(ingredients.map((item) => item.name));
    [...pan.bodies.keys()].forEach((name) => {
      if (!names.has(name)) pan.bodies.delete(name);
    });
    const launch = prefersStill() ? null : launchRef.current;
    const middle = centre();
    let order = 0;
    names.forEach((name) => {
      if (pan.bodies.has(name)) return;
      pan.add(name, launch
        ? { from: { x: launch.x - middle.x, y: launch.y - middle.y }, delay: order * 0.08 }
        : undefined);
      order += 1;
    });
    launchRef.current = null;
    if (order && !launch) pan.settle();
    paint();
    wake();
  }, [ingredients, launchRef, pan, paint, wake]);

  useEffect(() => {
    cookingRef.current = cooking;
    if (cooking) wake();
  }, [cooking, wake]);

  const takeOut = (name) => {
    const item = itemsRef.current.get(name);
    if (!item || prefersStill()) {
      onRemove(name);
      return;
    }
    item.firstChild
      .animate(
        [{ transform: 'none', opacity: 1 }, { transform: 'translateY(-70px) scale(1.25)', opacity: 0 }],
        { duration: 220, easing: 'cubic-bezier(0.3, 0, 0.7, 1)', fill: 'forwards' },
      )
      .finished.then(() => onRemove(name), () => onRemove(name));
  };

  useEffect(() => {
    controlRef.current = {
      shake: () => {
        if (prefersStill()) return;
        pan.toss();
        wake();
      },
    };
  }, [controlRef, pan, wake]);

  const startDrag = (event, name) => {
    if (cooking || event.button !== 0) return;
    const body = pan.bodies.get(name);
    if (!body || body.flight) return;
    event.currentTarget.setPointerCapture(event.pointerId);
    const middle = centre();
    dragRef.current = {
      name,
      body,
      dx: body.x - (event.clientX - middle.x),
      dy: body.y - (event.clientY - middle.y),
      startX: event.clientX,
      startY: event.clientY,
      moved: false,
      time: event.timeStamp,
    };
  };

  const drag = (event) => {
    const held = dragRef.current;
    if (!held) return;
    if (!held.moved && Math.hypot(event.clientX - held.startX, event.clientY - held.startY) < TAP_DISTANCE) return;
    held.moved = true;
    const { body } = held;
    const middle = centre();
    const x = event.clientX - middle.x + held.dx;
    const y = event.clientY - middle.y + held.dy;
    const seconds = Math.max((event.timeStamp - held.time) / 1000, 0.008);
    body.held = true;
    body.vx = body.vx * 0.5 + ((x - body.x) / seconds) * 0.5;
    body.vy = body.vy * 0.5 + ((y - body.y) / seconds) * 0.5;
    body.x = x;
    body.y = y;
    held.time = event.timeStamp;
    wake();
  };

  const endDrag = (event) => {
    const held = dragRef.current;
    if (!held?.moved) return;
    const { body, name } = held;
    body.held = false;
    const speed = Math.hypot(body.vx, body.vy);
    // A pause before letting go means "put it here", not "throw it".
    const keep = event.timeStamp - held.time > 90 ? 0 : Math.min(1, 1400 / Math.max(speed, 1));
    body.vx *= keep;
    body.vy *= keep;
    body.spin = body.vx * 0.4;
    if (Math.hypot(body.x, body.y) > pan.radius() * 1.2) takeOut(name);
    wake();
  };

  const tap = (name) => {
    const wasDrag = dragRef.current?.moved;
    dragRef.current = null;
    if (!wasDrag && !cooking) takeOut(name);
  };

  return (
    <div
      className="pan"
      data-cooking={cooking || undefined}
      onDragOver={(event) => {
        if (event.dataTransfer.types.includes('application/x-food')) event.preventDefault();
      }}
      onDrop={(event) => {
        const name = event.dataTransfer.getData('application/x-food');
        if (name) onDropFood(name, { x: event.clientX, y: event.clientY });
      }}
    >
      {PAN_ART}
      {ingredients.length ? null : <div className="pan__empty">{children}</div>}
      <ul className="pan__foods" ref={listRef} aria-label="In your pan">
        {ingredients.map(({ name, confidence }) => {
          const unsure = confidence != null && confidence < 0.7;
          return (
            <li
              key={name}
              ref={(element) => {
                if (element) itemsRef.current.set(name, element);
                else itemsRef.current.delete(name);
              }}
            >
              <button
                type="button"
                aria-label={`Take out ${name}${unsure ? ', not sure about this one' : ''}`}
                title={unsure ? `Is this ${name}? Tap to take it out.` : undefined}
                data-unsure={unsure || undefined}
                onPointerDown={(event) => startDrag(event, name)}
                onPointerMove={drag}
                onPointerUp={endDrag}
                onPointerCancel={(event) => {
                  endDrag(event);
                  dragRef.current = null;
                }}
                onClick={() => tap(name)}
              >
                <Food name={name} />
                <span>{name}{unsure ? '?' : ''}</span>
              </button>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
