import { useLayoutEffect, useRef, useState } from 'react';
import GoLink from './GoLink';
import Plate from './Plate';
import { recipeTint } from '../utils/foods';
import { prefersStill, withTransition } from '../utils/motion';
import { cookMinutes, recipeFacts, recipeTitle, shoppingLines } from '../utils/recipe';
import './RecipeGrid.css';

const SORTS = [['match', 'Best match'], ['missing', 'Fewest to get'], ['time', 'Quickest']];

const readyLines = (recipe, checks = {}) =>
  shoppingLines(recipe).map((line) => ({ ...line, ready: Boolean(checks[line.text] ?? !line.need) }));

/** Cards that open a recipe. `deal` deals them out like a hand of cards. */
export default function RecipeGrid({ items, basePath, checks, showMissing = false, deal = false }) {
  const [sort, setSort] = useState('match');
  const gridRef = useRef(null);

  const cards = items.map(({ id, recipe }) => {
    const lines = showMissing
      ? readyLines(recipe, checks?.[id])
      : recipe.ingredients.map((text) => ({ text, ready: true }));
    return { id, recipe, lines, missing: lines.filter((line) => !line.ready).length };
  });
  if (sort === 'missing') cards.sort((a, b) => a.missing - b.missing);
  if (sort === 'time') cards.sort((a, b) => cookMinutes(a.recipe) - cookMinutes(b.recipe));

  useLayoutEffect(() => {
    if (!deal || prefersStill()) return;
    const grid = gridRef.current.getBoundingClientRect();
    [...gridRef.current.children].forEach((card, index) => {
      const box = card.getBoundingClientRect();
      const x = grid.left + grid.width / 2 - (box.left + box.width / 2);
      const y = window.innerHeight - box.top;
      card.animate(
        [
          { transform: `translate(${x}px, ${y}px) rotate(${index % 2 ? 14 : -14}deg) scale(0.7)` },
          { transform: 'none' },
        ],
        { duration: 620, delay: 120 + index * 90, easing: 'cubic-bezier(0.2, 1.15, 0.35, 1)', fill: 'backwards' },
      );
    });
  }, [deal]);

  return (
    <>
      {showMissing && items.length > 1 ? (
        <fieldset className="sorts">
          <legend className="visually-hidden">Sort recipes</legend>
          {SORTS.map(([value, label]) => (
            <label key={value}>
              <input
                type="radio"
                name="sort"
                className="visually-hidden"
                checked={sort === value}
                onChange={() => withTransition(() => setSort(value))}
              />
              <span>{label}</span>
            </label>
          ))}
        </fieldset>
      ) : null}
      <ul className="recipe-grid" ref={gridRef}>
        {cards.map(({ id, recipe, lines, missing }) => (
          <li
            key={id}
            className="tray card"
            style={{ '--tint': recipeTint(recipe), viewTransitionName: `card-${id}` }}
          >
            <div className="card__plate">
              <Plate lines={lines} style={{ viewTransitionName: `plate-${id}` }} />
            </div>
            <div className="card__text">
              <h2><GoLink to={`${basePath}/${id}`}>{recipeTitle(recipe)}</GoLink></h2>
              <p>{recipeFacts(recipe)}</p>
              {showMissing ? (
                <div className="card__have">
                  <span>{missing ? `${missing} to get` : 'You have everything'}</span>
                  <span className="card__meter" aria-hidden="true">
                    {lines.map((line, index) => <i key={index} data-ready={index < lines.length - missing || undefined} />)}
                  </span>
                </div>
              ) : null}
            </div>
          </li>
        ))}
      </ul>
    </>
  );
}
