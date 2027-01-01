import Food from './Food';
import { foodLook } from '../utils/foods';

const MAX_FOODS = 8;
const NOT_WORTH_DRAWING = /\bwater\b/i;

/** One drawing per kind of food. It counts as ready if any line using it is. */
function foodsFor(lines) {
  const foods = new Map();
  lines.forEach(({ text, ready }) => {
    if (NOT_WORTH_DRAWING.test(text)) return;
    const { key, unknown } = foodLook(text);
    const food = foods.get(key);
    if (food) food.ready ||= ready;
    else foods.set(key, { key, name: text, ready, unknown });
  });
  // Plain jars stand for foods without a drawing, so they go on last.
  return [...foods.values()].sort((a, b) => Number(!!a.unknown) - Number(!!b.unknown)).slice(0, MAX_FOODS);
}

function place(index, count) {
  if (count === 1) return { x: 100, y: 100, size: 84 };
  const centred = count > 4;
  if (centred && index === 0) return { x: 100, y: 100, size: 52 };
  const around = centred ? count - 1 : count;
  const angle = ((index - (centred ? 1 : 0)) / around) * Math.PI * 2 - Math.PI / 2;
  const reach = centred ? 50 : 33;
  return {
    x: 100 + Math.cos(angle) * reach,
    y: 100 + Math.sin(angle) * reach,
    size: centred ? 42 : 56,
  };
}

/** A recipe as a plate of its own ingredients. Missing ones look faded. */
export default function Plate({ lines, ...svg }) {
  const foods = foodsFor(lines);
  return (
    <svg className="plate" viewBox="0 0 200 200" aria-hidden="true" {...svg}>
      <circle cx="100" cy="100" r="97" fill="#1d3a92" />
      <circle cx="100" cy="100" r="92" fill="#fff" />
      <circle cx="100" cy="100" r="76" fill="#eaf1fc" />
      <g className="plate__foods">
        {foods.map(({ key, name, ready }, index) => {
          const { x, y, size } = place(index, foods.length);
          return (
            <g key={key} transform={`translate(${x} ${y})`}>
              <g className="plate__food" data-ready={ready || undefined}>
                <Food name={name} x={-size / 2} y={-size / 2} width={size} height={size} />
              </g>
            </g>
          );
        })}
      </g>
    </svg>
  );
}
