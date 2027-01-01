// Foods sliding around a round pan seen from above. Positions are measured
// from the centre of the pan; `z` is height above it, for hops and throws.

const FRICTION = 3.2;
const PULL = 1.4; // the pan dips slightly towards the middle
const GRAVITY = 1500;
const FLIGHT = 0.62; // seconds
const BOUNCE = 0.35;

const random = (min, max) => min + Math.random() * (max - min);

export function createPan() {
  const bodies = new Map();
  let radius = 200;
  let sinceToss = 0;

  const foodRadius = () =>
    Math.max(21, Math.min(radius * 0.24, radius * Math.sqrt(0.6 / Math.max(bodies.size, 1))));

  const spot = () => {
    const angle = random(0, Math.PI * 2);
    const distance = Math.sqrt(Math.random()) * radius * 0.6;
    return { x: Math.cos(angle) * distance, y: Math.sin(angle) * distance };
  };

  /** Add a food. With `from` it is thrown in from there, after `delay` seconds. */
  function add(name, { from, delay = 0 } = {}) {
    const to = spot();
    bodies.set(name, {
      x: from ? from.x : to.x,
      y: from ? from.y : to.y,
      z: 0,
      vx: 0,
      vy: 0,
      vz: 0,
      angle: random(-18, 18),
      spin: 0,
      r: foodRadius(),
      flight: from ? { from, to, t: -delay / FLIGHT, turn: random(-1, 1) * 260 } : null,
      held: false,
    });
  }

  function toss(power = 1) {
    sinceToss = 0;
    bodies.forEach((body) => {
      if (body.flight || body.held) return;
      body.vz = random(220, 430) * power;
      body.vx += random(-170, 170) * power;
      body.vy += random(-170, 170) * power;
      body.spin = random(-240, 240) * power;
    });
  }

  function fly(body, dt) {
    const { flight } = body;
    flight.t += dt / FLIGHT;
    if (flight.t < 0) return;
    const t = Math.min(flight.t, 1);
    body.x = flight.from.x + (flight.to.x - flight.from.x) * t;
    body.y = flight.from.y + (flight.to.y - flight.from.y) * t;
    body.z = Math.sin(Math.PI * t) * 150;
    body.angle = flight.turn * (1 - t) ** 2;
    if (t === 1) {
      body.flight = null;
      body.vx = (flight.to.x - flight.from.x) * 0.35;
      body.vy = (flight.to.y - flight.from.y) * 0.35;
      body.vz = 130;
      body.spin = random(-80, 80);
    }
  }

  function slide(body, dt) {
    const slow = Math.exp(-FRICTION * dt);
    body.vx = (body.vx - body.x * PULL * dt) * slow;
    body.vy = (body.vy - body.y * PULL * dt) * slow;
    body.x += body.vx * dt;
    body.y += body.vy * dt;
    body.angle += body.spin * dt;
    body.spin *= slow;
    if (body.z > 0 || body.vz > 0) {
      body.vz -= GRAVITY * dt;
      body.z += body.vz * dt;
      if (body.z <= 0) {
        body.z = 0;
        body.vz = body.vz < -160 ? -body.vz * BOUNCE : 0;
      }
    }
    const distance = Math.hypot(body.x, body.y);
    const limit = radius - body.r;
    if (distance > limit && distance > 0) {
      const nx = body.x / distance;
      const ny = body.y / distance;
      const out = body.vx * nx + body.vy * ny;
      body.x = nx * limit;
      body.y = ny * limit;
      if (out > 0) {
        body.vx -= (1 + BOUNCE) * out * nx;
        body.vy -= (1 + BOUNCE) * out * ny;
      }
    }
  }

  function separate(a, b) {
    if (a.flight || b.flight || Math.abs(a.z - b.z) > a.r) return;
    const dx = b.x - a.x || 0.01;
    const dy = b.y - a.y;
    const distance = Math.hypot(dx, dy);
    const overlap = (a.r + b.r) * 0.96 - distance;
    if (overlap <= 0) return;
    const nx = dx / distance;
    const ny = dy / distance;
    const share = a.held ? 0 : b.held ? 1 : 0.5;
    a.x -= nx * overlap * share * 0.6;
    a.y -= ny * overlap * share * 0.6;
    b.x += nx * overlap * (1 - share) * 0.6;
    b.y += ny * overlap * (1 - share) * 0.6;
    const closing = (a.vx - b.vx) * nx + (a.vy - b.vy) * ny;
    if (closing > 0) {
      const push = closing * (1 + BOUNCE) * 0.5;
      if (!a.held) {
        a.vx -= push * nx;
        a.vy -= push * ny;
      }
      if (!b.held) {
        b.vx += push * nx;
        b.vy += push * ny;
      }
    }
  }

  /** Move everything on. Returns false once the pan has come to rest. */
  function step(dt, cooking) {
    const size = foodRadius();
    let moving = cooking;
    sinceToss += dt;
    if (cooking && sinceToss > 1.15) toss(0.9);
    const all = [...bodies.values()];
    all.forEach((body) => {
      if (Math.abs(size - body.r) > 0.2) {
        body.r += (size - body.r) * Math.min(1, dt * 9);
        moving = true;
      }
      if (body.flight) fly(body, dt);
      else if (!body.held) slide(body, dt);
    });
    for (let i = 0; i < all.length; i += 1) {
      for (let j = i + 1; j < all.length; j += 1) separate(all[i], all[j]);
    }
    return moving || all.some((body) =>
      body.flight || body.held || body.z > 0 || Math.hypot(body.vx, body.vy) > 3);
  }

  return {
    bodies,
    add,
    toss,
    step,
    settle: () => {
      for (let i = 0; i < 240; i += 1) step(1 / 60, false);
    },
    resize: (value) => {
      radius = value;
    },
    radius: () => radius,
  };
}
