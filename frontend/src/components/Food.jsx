import { memo } from 'react';
import { foodLook } from '../utils/foods';

const STEM = '#3f9148';
const STEM_DARK = '#2b6f36';
const COBALT = '#2446a8';
const CREAM = '#fbeed8';

const line = (d, stroke, width = 2.5) => (
  <path d={d} fill="none" stroke={stroke} strokeWidth={width} strokeLinecap="round" strokeLinejoin="round" />
);
const dots = (points, r, fill) => points.map(([x, y]) => <circle key={`${x}-${y}`} cx={x} cy={y} r={r} fill={fill} />);
const shine = (d) => line(d, 'rgb(255 255 255 / 0.55)', 3.5);

/* Each drawing fills a 64 by 64 square. `c` is the main colour, `d` the darker one. */
const DRAWINGS = {
  tomato: (c, d) => (
    <>
      <path d="M32 15c13-6 27 3 27 18S47 59 32 59 5 48 5 33s14-24 27-18Z" fill={c} />
      <path d="M52 17c4 24-12 37-32 39 4 2 8 3 12 3 15 0 27-11 27-26 0-7-3-12-7-16Z" fill={d} />
      <path d="M32 17c-4-6-10-7-15-5 4 1 7 4 7 8 3-1 6 0 8 6 2-6 5-7 8-6 0-4 3-7 7-8-5-2-11-1-15 5Z" fill={STEM} />
      {line('M32 16c0-4 1-7 4-10', STEM_DARK, 3.5)}
      {shine('M12 34c0-5 2-9 5-11')}
    </>
  ),
  onion: (c, d) => (
    <>
      {line('M27 56l-2 5M32 57v5M37 56l2 5', '#b99a6a')}
      <path d="M32 5c1 9 6 13 13 17 8 5 13 10 13 18 0 10-11 17-26 17S6 50 6 40c0-8 5-13 13-18 7-4 12-8 13-17Z" fill={c} stroke={d} strokeWidth="2" />
      {line('M31 14c-10 12-13 26-7 41M33 14c10 12 13 26 7 41M32 20v36', d, 2)}
      {shine('M13 40c0-5 3-8 6-10')}
    </>
  ),
  garlic: (c, d) => (
    <>
      <path d="M30 5h5c0 9 3 12 9 17 7 5 11 10 11 18 0 11-9 18-23 18S9 51 9 40c0-8 4-13 11-18 7-5 10-8 10-17Z" fill={c} stroke={d} strokeWidth="2.5" />
      <path d="M32 24c8 8 10 22 3 34h-6c-7-12-5-26 3-34Z" fill={d} opacity="0.3" />
      {line('M31 18C20 28 18 44 24 57M33 18c11 10 13 26 7 39', d, 2)}
    </>
  ),
  carrot: (c, d) => (
    <>
      <path d="M38 24c-1-9 3-16 10-20 1 5 0 8-2 11 4-3 9-4 14-3-2 6-7 11-14 14Z" fill={STEM} />
      <path d="M19 22c6-7 16-7 21-1s4 13-2 18L11 59c-4 3-8-1-6-5l10-24c1-3 2-6 4-8Z" fill={c} />
      <path d="M41 23c3 6 2 11-3 16L11 59c-3 2-6 0-6-3 14-6 28-17 36-33Z" fill={d} />
      {line('M21 27l6 4M15 39l6 4M31 22l3 4', d)}
    </>
  ),
  potato: (c, d) => (
    <>
      <path d="M13 18c9-11 27-11 37 0s11 26 0 35-28 7-37-3-8-22 0-32Z" fill={c} />
      <path d="M54 24c6 11 4 22-4 29-11 9-26 7-35-1 19 4 36-8 39-28Z" fill={d} />
      {dots([[22, 27], [35, 22], [29, 39], [42, 34]], 2, d)}
      {shine('M13 30c1-4 3-7 6-9')}
    </>
  ),
  pepper: (c, d) => (
    <>
      <path d="M32 18c6-7 21-6 24 5 3 13-6 35-14 36-5 0-5-3-10-3s-5 3-10 3C14 58 5 36 8 23c3-11 18-12 24-5Z" fill={c} />
      <path d="M54 19c2 18-8 32-22 37 5 0 5 3 10 3 8-1 17-23 14-36-1-2-1-3-2-4Z" fill={d} />
      {line('M32 21c-4 11-4 22-1 34', d)}
      <path d="M26 20c1-5 3-6 4-8 1-3 3-6 6-8l5 3c-3 3-4 5-4 8 1 1 2 2 2 5-4 3-9 3-13 0Z" fill={STEM} />
      {shine('M14 32c-1-4 0-7 2-9')}
    </>
  ),
  chili: (c, d) => (
    <>
      <path d="M44 15c8 1 10 9 7 18C46 49 30 59 8 59c13-6 19-14 21-27 2-11 7-18 15-17Z" fill={c} />
      <path d="M51 20c0 20-14 34-43 39 22 0 38-10 43-26 2-5 2-10 0-13Z" fill={d} />
      <path d="M35 19c2-5 6-6 9-6 1-4 4-7 9-9l3 4c-3 2-5 4-5 7 2 2 3 4 3 7-6-4-12-5-19-3Z" fill={STEM} />
    </>
  ),
  eggplant: (c, d) => (
    <>
      <path d="M41 17c10 4 15 15 10 27-6 14-24 20-36 13S4 36 14 28c8-6 14-4 20-10 2-2 5-2 7-1Z" fill={c} />
      <path d="M50 24c-2 20-16 32-38 31 1 1 2 2 3 2 12 7 30 1 36-13 3-7 2-14-1-20Z" fill={d} />
      <path d="M30 20c1-7 6-10 12-10l7-7 5 4-6 8c4 5 4 10 2 15-4-6-11-10-20-10Z" fill={STEM} />
      {shine('M12 42c0-4 2-7 6-9')}
    </>
  ),
  cucumber: (c, d) => (
    <>
      <g transform="rotate(-38 30 28)">
        <rect x="-1" y="15" width="62" height="25" rx="12.5" fill={c} />
        {line('M10 22h10M28 21h12M16 31h14M38 30h12', d, 3)}
      </g>
      <circle cx="44" cy="45" r="15" fill={d} />
      <circle cx="44" cy="45" r="12" fill="#e5f3bf" />
      {dots([[44, 39], [50, 43], [48, 50], [40, 50], [38, 43]], 1.7, '#a9cf6c')}
    </>
  ),
  broccoli: (c, d) => (
    <>
      <path d="M22 34h20l-4 22c-1 5-11 5-12 0Z" fill="#a9cf7c" />
      {dots([[16, 28], [48, 28], [32, 32]], 12, d)}
      {dots([[20, 20], [44, 20], [32, 15]], 12, c)}
      {dots([[18, 28], [46, 28], [32, 26]], 9, c)}
      {dots([[20, 18], [32, 12], [44, 20], [26, 27], [39, 28]], 2, d)}
    </>
  ),
  leaf: (c, d) => (
    <>
      <path d="M12 52C2 28 20 5 58 6c2 36-20 56-46 46Z" fill={c} />
      <path d="M58 6c2 36-20 56-46 46C28 42 44 26 58 6Z" fill={d} />
      {line('M5 60C18 44 32 30 46 18', '#a8d88d', 3)}
      {line('M24 40l-2-13M34 30l-1-11M26 38l14 2M37 27l11 1', '#a8d88d', 2)}
    </>
  ),
  lettuce: (c, d) => (
    <>
      <path d="M32 59C13 59 4 46 7 30c3 1 5-1 4-6 2-4 5-6 9-6 2-7 7-11 12-11s10 4 12 11c4 0 7 2 9 6-1 5 1 7 4 6 3 16-6 29-25 29Z" fill={d} />
      <path d="M32 59c-13 0-20-9-18-20 3 0 5-3 4-7 3 0 5-3 5-7 3-2 6-3 9-3s6 1 9 3c0 4 2 7 5 7-1 4 1 7 4 7 2 11-5 20-18 20Z" fill={c} />
      {line('M32 57V30M32 50l-9-10M32 50l9-10', '#f2fadb', 3)}
    </>
  ),
  herb: (c, d) => (
    <>
      {line('M32 61C31 44 32 28 34 14', d, 3)}
      <path d="M34 20c-7-5-7-12 0-17 7 5 7 12 0 17Z" fill={c} />
      <path d="M32 31c-9 2-17-2-20-12 10-2 17 2 20 12ZM34 31c9 2 17-2 20-12-10-2-17 2-20 12Z" fill={c} />
      <path d="M31 47c-9 3-19-1-23-12 11-2 20 2 23 12ZM33 47c9 3 19-1 23-12-11-2-20 2-23 12Z" fill={d} />
    </>
  ),
  mushroom: (c, d) => (
    <>
      <path d="M23 34h18l3 18c1 9-25 9-24 0Z" fill={CREAM} />
      <path d="M35 34h6l3 18c0 4-5 6-10 7 3-7 3-16 1-25Z" fill="#e5d0b1" />
      <path d="M4 34C4 17 17 6 32 6s28 11 28 28c0 6-56 6-56 0Z" fill={c} />
      <path d="M4 34c0-1 0-3 .5-5 17 5 38 5 55 0 .5 2 .5 4 .5 5 0 6-56 6-56 0Z" fill={d} />
      {dots([[24, 17], [41, 20], [14, 26]], 3.2, CREAM)}
    </>
  ),
  corn: (c, d) => (
    <>
      <path d="M32 3c10 0 14 13 14 27S41 58 32 58 18 44 18 30 22 3 32 3Z" fill={c} />
      {line('M25 9v44M32 6v50M39 9v44M20 18h24M18 27h28M18 36h28', d, 1.8)}
      <path d="M32 62C13 60 6 45 9 27c12 6 20 18 23 35ZM32 62c19-2 26-17 23-35-12 6-20 18-23 35Z" fill={STEM} />
    </>
  ),
  pod: (c, d) => (
    <>
      <path d="M4 16c3 28 26 47 55 39C50 35 28 36 4 16Z" fill={d} />
      {dots([[19, 31], [29, 38], [40, 43], [50, 47]], 6.5, c)}
      {line('M4 16c-1-4 0-7 2-10', d, 3.5)}
      {dots([[17, 29], [27, 36], [38, 41]], 1.8, 'rgb(255 255 255 / 0.6)')}
    </>
  ),
  stalks: (c, d) => (
    <>
      <path d="M16 24C8 20 8 10 15 6c2-4 10-4 12 0 4-4 10-4 13 0 4-3 10-1 11 3 6 5 4 13-4 15Z" fill={d} />
      {line('M18 56l4-34', c, 10)}
      {line('M46 56l-4-34', c, 10)}
      {line('M32 57V20', c, 11)}
      {line('M30 54V26M18 52l3-26M45 52l-3-26', 'rgb(255 255 255 / 0.5)', 2)}
    </>
  ),
  avocado: (c, d) => (
    <>
      <path d="M32 4c9 0 11 11 15 19 4 7 9 12 9 20 0 10-11 17-24 17S8 53 8 43c0-8 5-13 9-20 4-8 6-19 15-19Z" fill={c} />
      <path d="M32 10c6 0 7 9 11 17 3 6 7 10 7 16 0 7-8 12-18 12s-18-5-18-12c0-6 4-10 7-16 4-8 5-17 11-17Z" fill="#e4ee9f" />
      <circle cx="32" cy="42" r="9.5" fill={d} />
      {shine('M27 40c1-2 2-3 4-3')}
    </>
  ),
  citrus: (c, d) => (
    <>
      <circle cx="32" cy="32" r="27" fill={c} />
      <circle cx="32" cy="32" r="22.5" fill="#fffdf0" />
      <circle cx="32" cy="32" r="20" fill={d} />
      {line('M32 12v40M12 32h40M18 18l28 28M46 18L18 46', '#fffdf0', 2.6)}
    </>
  ),
  apple: (c, d) => (
    <>
      <path d="M32 19c7-7 26-5 26 14 0 14-11 26-18 26-4 0-4-2-8-2s-4 2-8 2C17 59 6 47 6 33c0-19 19-21 26-14Z" fill={c} />
      <path d="M52 19c3 18-8 33-24 38 1-1 2 0 4 0 4 0 4 2 8 2 7 0 18-12 18-26 0-7-2-11-6-14Z" fill={d} />
      {line('M32 20c0-6 1-10 4-14', '#7a4a2a', 3.5)}
      <path d="M36 14c3-7 10-9 17-7-2 7-9 11-17 7Z" fill={STEM} />
      {shine('M13 34c0-5 2-8 5-10')}
    </>
  ),
  strawberry: (c, d) => (
    <>
      <path d="M32 61C17 52 5 36 8 24c2-9 15-10 24-6 9-4 22-3 24 6 3 12-9 28-24 37Z" fill={c} />
      {dots([[20, 30], [32, 32], [44, 30], [26, 41], [38, 41], [32, 50]], 1.9, '#ffe08a')}
      <path d="M32 22c-4-1-6 3-11 2 1-4 0-6-4-8 5-2 9-1 12 0l3-9 3 9c3-1 7-2 12 0-4 2-5 4-4 8-5 1-7-3-11-2Z" fill={STEM} />
      {line('M14 27c0 3 1 6 2 8', d)}
    </>
  ),
  berries: (c, d) => (
    <>
      {dots([[21, 25], [43, 24]], 14, d)}
      {dots([[32, 42]], 16, c)}
      {dots([[20, 23], [42, 22]], 12.5, c)}
      {dots([[20, 20], [42, 19], [32, 38]], 3.6, d)}
      {shine('M21 44c0-3 1-5 3-7')}
    </>
  ),
  banana: (c, d) => (
    <>
      <path d="M13 6c1 22 15 37 43 34 5 0 6 6 1 9C31 65 2 44 5 9c0-4 8-7 8-3Z" fill={c} />
      <path d="M8 20c5 24 24 35 51 27-1 1-1 1-2 2C34 63 9 48 8 20Z" fill={d} />
      {line('M9 9V4', '#7a5a2a', 5)}
    </>
  ),
  egg: (c, d) => (
    <>
      <path d="M20 10c10-8 21-1 29 3s13 15 7 24-3 20-18 21-19-4-27-10S4 20 20 10Z" fill={c} stroke={d} strokeWidth="2.5" />
      <circle cx="31" cy="32" r="12" fill="#ffb81f" />
      {shine('M24 31c0-3 2-5 5-6')}
    </>
  ),
  cheese: (c, d) => (
    <>
      <path d="M4 31L42 10c9 2 16 10 18 21Z" fill="#ffe08a" />
      <path d="M4 31h56v20c0 2-1 3-3 3H7c-2 0-3-1-3-3Z" fill={c} />
      {dots([[17, 43], [47, 40]], 5, d)}
      {dots([[32, 48], [33, 36]], 3, d)}
      <ellipse cx="40" cy="21" rx="5" ry="3" fill={c} />
    </>
  ),
  block: (c, d) => (
    <>
      <path d="M5 28l12-12h42L47 28Z" fill={c} stroke={d} strokeWidth="2" strokeLinejoin="round" />
      <path d="M47 28l12-12v22L47 51Z" fill={d} stroke={d} strokeWidth="2" strokeLinejoin="round" />
      <path d="M5 28h42v23H5Z" fill={c} stroke={d} strokeWidth="2" strokeLinejoin="round" />
      {line('M19 29v21M33 29v21', d, 2)}
    </>
  ),
  carton: (c, d) => (
    <>
      <path d="M15 24l8-13h22l6 13v35H15Z" fill={c} stroke="#b9c8e6" strokeWidth="2" strokeLinejoin="round" />
      <path d="M23 4h22v8H23Z" fill={d} />
      <path d="M16 36c6-5 11 4 18 0s11-3 16 0v22H16Z" fill={d} />
      {line('M15 24h36', '#b9c8e6', 2)}
    </>
  ),
  tub: (c, d) => (
    <>
      <path d="M11 22h42l-6 33c-1 5-29 5-30 0Z" fill={c} stroke="#b9c8e6" strokeWidth="2" />
      <path d="M13 32h38l-3 15H16Z" fill={d} />
      <rect x="7" y="12" width="50" height="11" rx="4" fill={d} />
      <circle cx="32" cy="39" r="5" fill={c} />
    </>
  ),
  drumstick: (c, d) => (
    <>
      {line('M24 42L12 54', CREAM, 8)}
      {dots([[8, 52], [13, 58]], 5, CREAM)}
      <path d="M24 12C36 1 60 8 60 27c0 15-15 23-27 20-5-1-8 0-10-2s-2-5-4-9c-4-9-2-18 5-24Z" fill={c} />
      <path d="M56 15c2 18-12 30-31 30 2 1 5 1 8 2 12 3 27-5 27-20 0-5-2-9-4-12Z" fill={d} />
      {shine('M25 24c1-4 4-7 8-8')}
    </>
  ),
  steak: (c, d) => (
    <>
      <path d="M10 18C20 3 50 4 57 22c6 17-8 21-16 25S29 61 17 58 0 33 10 18Z" fill={CREAM} />
      <path d="M15 21C23 9 46 10 52 24c4 12-7 15-14 19S27 54 19 53s-13-20-4-32Z" fill={c} />
      <circle cx="26" cy="27" r="7" fill={CREAM} stroke={d} strokeWidth="2.5" />
      {line('M38 22c4 1 6 4 6 8M22 42c4 1 7 0 10-3', d)}
    </>
  ),
  fish: (c, d) => (
    <>
      <path d="M4 33C14 13 36 12 47 28l13-11c-3 10-3 20 0 31L47 37C36 54 14 53 4 33Z" fill={c} />
      <path d="M4 33c12 8 30 9 43 4C36 54 14 53 4 33Z" fill="rgb(255 255 255 / 0.5)" />
      <path d="M24 18c4-7 10-9 16-8-1 5-1 8-1 11Z" fill={d} />
      {line('M21 24c4 5 4 12 0 17M31 27c2 4 2 7 0 11', d)}
      <circle cx="13" cy="30" r="2.5" fill="#1b2a5e" />
    </>
  ),
  shrimp: (c, d) => (
    <>
      <path d="M50 11C27 2 7 16 7 36c0 17 15 25 30 21l12 5-3-9 9-5-16-3c-9 3-18-1-18-10 0-10 11-14 24-11 7 1 10-10 5-13Z" fill={c} />
      {line('M26 12l7 14M13 21l11 10M8 38h13M14 51l9-9M29 58l3-12', d)}
      <circle cx="46" cy="16" r="2.3" fill="#1b2a5e" />
      {line('M52 12c3-3 6-4 9-4', d, 2)}
    </>
  ),
  bread: (c, d) => (
    <>
      <path d="M10 31C0 24 4 8 18 8h28c14 0 18 16 8 23v22c0 3-2 5-5 5H15c-3 0-5-2-5-5Z" fill={d} />
      <path d="M15 28c-9-4-6-15 3-15h28c9 0 12 11 3 15v22c0 2-1 3-3 3H18c-2 0-3-1-3-3Z" fill={c} />
      {dots([[24, 24], [38, 29], [28, 40], [41, 43]], 2, d)}
    </>
  ),
  round: (c, d) => (
    <>
      <circle cx="32" cy="33" r="27" fill={d} />
      <circle cx="32" cy="31" r="27" fill={c} />
      {dots([[20, 22], [38, 18], [46, 34], [28, 38], [18, 36], [37, 48]], 3, d)}
    </>
  ),
  pasta: (c, d) => (
    <>
      <circle cx="32" cy="33" r="26" fill={d} />
      {line('M9 30c6-22 40-24 46 0M12 42c-2-26 34-32 38-8 2 18-26 22-28 6-1-12 16-14 17-4 0 6-8 7-9 2M14 48c8 12 32 10 38-6M20 54c8 4 18 3 24-1', c, 5)}
    </>
  ),
  bowl: (c, d) => (
    <>
      <path d="M8 32c1-15 12-23 24-23s23 8 24 23Z" fill={c} stroke={d} strokeWidth="2" />
      {dots([[22, 24], [32, 18], [42, 24], [28, 28], [37, 28]], 2.6, d)}
      <path d="M3 31h58c0 14-9 25-20 27v3H23v-3C12 56 3 45 3 31Z" fill={COBALT} />
      {line('M12 38c2 6 5 10 9 12', 'rgb(255 255 255 / 0.4)', 3)}
    </>
  ),
  sack: (c, d) => (
    <>
      <path d="M15 19h34c7 12 9 26 4 39-12 3-30 3-42 0-5-13-3-27 4-39Z" fill={c} stroke={d} strokeWidth="2.5" />
      <path d="M13 6h38l-4 13H17Z" fill={c} stroke={d} strokeWidth="2.5" strokeLinejoin="round" />
      {line('M16 19h32', COBALT, 4)}
      <rect x="21" y="30" width="22" height="16" rx="3" fill={COBALT} opacity="0.85" />
    </>
  ),
  bottle: (c, d) => (
    <>
      <rect x="25" y="3" width="14" height="9" rx="2.5" fill={d} />
      <path d="M26 12h12v9c0 5 9 7 9 15v20c0 3-2 5-5 5H22c-3 0-5-2-5-5V36c0-8 9-10 9-15Z" fill={c} />
      <rect x="17" y="37" width="30" height="14" fill="#fffdf0" />
      <circle cx="32" cy="44" r="4.5" fill={d} />
      {shine('M23 33c1-3 3-5 5-6')}
    </>
  ),
  jar: (c, d) => (
    <>
      <rect x="10" y="15" width="44" height="45" rx="9" fill={c} stroke="rgb(27 42 94 / 0.12)" strokeWidth="2" />
      <rect x="14" y="5" width="36" height="11" rx="3.5" fill={COBALT} />
      <rect x="10" y="29" width="44" height="18" fill={d} />
      {line('M20 38h24', c, 4)}
    </>
  ),
  nut: (c, d) => (
    <>
      <path d="M21 6c11-5 21 4 19 14-1 5 1 7 5 10 11 7 12 21 3 28s-24 3-27-8c-2-6-4-9-7-14C7 25 10 11 21 6Z" fill={c} />
      <path d="M45 30c11 7 12 21 3 28-7 5-16 4-22-1 16 2 24-10 19-27Z" fill={d} />
      {line('M21 14l2 3M29 15l-1 4M22 25l2 3M31 36l2 3M40 41l-1 4M32 47l2 3', d)}
    </>
  ),
  ginger: (c, d) => (
    <>
      <path d="M8 45c-7-9 2-19 11-16 2-5-3-14 6-18 9-3 13 6 12 14 7 0 8-10 17-8s8 17-2 19c3 8-1 17-10 17-7 0-7-5-12-6-8 6-18 5-22-2Z" fill={c} />
      {line('M13 38c2 3 2 6 1 9M24 20c3 0 6 0 9-1M47 22c1 3 2 6 1 9M39 42c3-1 6-1 9 1', d)}
    </>
  ),
};

/** A drawn ingredient. Works on its own and nested inside another SVG. */
function Food({ name, ...svg }) {
  const { drawing, main, dark } = foodLook(name);
  return (
    <svg viewBox="0 0 64 64" aria-hidden="true" {...svg}>
      {DRAWINGS[drawing](main, dark)}
    </svg>
  );
}

export default memo(Food);
