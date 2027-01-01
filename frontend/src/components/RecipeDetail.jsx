import { ArrowLeft, Check, Repeat2 } from 'lucide-react';
import GoLink from './GoLink';
import Method from './Method';
import Plate from './Plate';
import RecipeChat from './RecipeChat';
import { useSwappedMethod } from '../hooks/useSwappedMethod';
import { useSwaps } from '../hooks/useSwaps';
import { foodLook, recipeTint } from '../utils/foods';
import { recipeFacts, recipeOrigin, recipeSite, recipeTitle, shoppingLines, withSwaps } from '../utils/recipe';
import './RecipeDetail.css';

function Ingredient({ line, value, swappedText, onChange }) {
  const swappedFor = typeof value === 'string' ? value : null;
  const ready = Boolean(value);
  return (
    <li className="ingredient" data-ready={ready || undefined}>
      <label>
        <input
          type="checkbox"
          className="visually-hidden"
          checked={ready}
          onChange={() => onChange(!ready)}
        />
        <span className="ingredient__box"><Check size={16} strokeWidth={4} aria-hidden="true" /></span>
        <span className="ingredient__text">
          {swappedFor ? <><del>{line.text}</del> <strong>{swappedText || swappedFor}</strong></> : line.text}
        </span>
      </label>
      {line.swaps.map((swap) => {
        const name = swap.substitute || swap.name;
        const used = swappedFor === name;
        return ready && !used ? null : (
          <div key={name} className="swap">
            <button type="button" aria-pressed={used} onClick={() => onChange(used ? false : name)}>
              <Repeat2 size={18} strokeWidth={2.5} aria-hidden="true" />
              {used ? 'Undo swap' : `Swap for ${name}`}
            </button>
            {swap.reason ? <p>{swap.reason}</p> : null}
          </div>
        );
      })}
    </li>
  );
}

/** Says whether the method below already fits the swaps in use. */
function SwapNote({ swaps, method }) {
  const names = new Intl.ListFormat('en').format(swaps.map((swap) => swap.substitute));
  if (method.error) {
    return (
      <div className="method__note" data-failed role="alert">
        <p>{method.error} The steps below still use the original ingredients:</p>
        <ul>
          {swaps.map((swap) => (
            <li key={swap.ingredient}>Use <strong>{swap.substitute}</strong> in place of {swap.ingredient}</li>
          ))}
        </ul>
        <button type="button" className="button" onClick={method.retry}>Try again</button>
      </div>
    );
  }
  return (
    <p className="method__note" data-waiting={method.waiting || undefined} role="status">
      <Repeat2 size={20} strokeWidth={2.5} aria-hidden="true" />
      <span>{method.waiting ? `Updating the steps for ${names}…` : `Steps updated for ${names}`}</span>
    </p>
  );
}

/**
 * One recipe. `checks` maps an ingredient line to true, false or the name of
 * its swap; lines without an entry start ticked only if the cook has them.
 * `renderAction` gets the recipe with the swaps in use.
 */
export default function RecipeDetail({
  id, recipe, basePath, backLabel, renderAction, checks = {}, setCheck, showMissing = false, profile, chat, setChat,
  ingredients, onSwapsFound,
}) {
  const site = recipeSite(recipe);
  const finding = useSwaps(recipe, ingredients, profile, onSwapsFound);
  const shopping = shoppingLines(recipe);
  const order = showMissing ? [...shopping].sort((a, b) => b.need - a.need) : shopping;
  const valueOf = (line) => checks[line.text] ?? (showMissing && !line.need);
  const left = shopping.filter((line) => !valueOf(line)).length;
  const onPlate = shopping.map((line) => {
    const value = valueOf(line);
    return { text: typeof value === 'string' ? value : line.text, ready: !showMissing || Boolean(value) };
  });

  const swaps = shopping
    .filter((line) => typeof valueOf(line) === 'string')
    .map((line) => ({ ingredient: line.text, substitute: valueOf(line) }));
  const method = useSwappedMethod(id, recipe, swaps, profile);
  // "2 small shallots, chopped" once the amounts are known, and "shallot" until then.
  const swapTexts = new Map(
    swaps.map((swap, index) => [swap.ingredient, method.result?.amounts[index] || swap.substitute]),
  );
  const cooking = withSwaps(recipe, swaps, method.result);

  return (
    <article className="recipe wrap">
      <GoLink to={basePath} className="recipe__back text-button">
        <ArrowLeft size={18} strokeWidth={2.5} aria-hidden="true" /> {backLabel}
      </GoLink>

      <header className="tray recipe__head" style={{ '--tint': recipeTint(recipe) }}>
        <Plate lines={onPlate} style={{ viewTransitionName: `plate-${id}` }} />
        <div>
          <h1>{recipeTitle(recipe)}</h1>
          <p>{recipeFacts(recipe)}</p>
          {recipe.note ? <p>{recipe.note}</p> : null}
          <p>{recipeOrigin(recipe)}</p>
          {recipe.source_url?.startsWith('https://en.wikibooks.org/') ? (
            <p className="recipe__credit">
              Adapted from the <a href={recipe.source_url} target="_blank" rel="noreferrer">Wikibooks Cookbook</a>
              {' '}under <a href="https://creativecommons.org/licenses/by-sa/4.0/" target="_blank" rel="noreferrer">CC BY-SA 4.0</a>
            </p>
          ) : null}
          {site ? (
            <p className="recipe__credit">
              Adapted from a recipe on <a href={recipe.source_url} target="_blank" rel="noreferrer">{site}</a>
            </p>
          ) : null}
          <div className="recipe__action">{renderAction({ recipe: cooking, swaps, waiting: method.waiting })}</div>
        </div>
      </header>

      <section className="tray ingredients">
        <div className="method__head">
          <h2>Ingredients</h2>
          {showMissing ? <p role="status">{left ? `${left} to get` : 'You have everything'}</p> : null}
        </div>
        {finding.waiting ? (
          <p className="method__note" data-waiting role="status">
            <Repeat2 size={20} strokeWidth={2.5} aria-hidden="true" />
            <span>Finding swaps for what you don’t have…</span>
          </p>
        ) : null}
        {finding.error ? (
          <div className="method__note" data-failed role="alert">
            <p>{finding.error}</p>
            <button type="button" className="button" onClick={finding.retry}>Try again</button>
          </div>
        ) : null}
        <ul>
          {order.map((line, index) => (
            <Ingredient
              key={`${line.text}-${index}`}
              line={showMissing ? line : { ...line, swaps: [] }}
              value={valueOf(line)}
              swappedText={swapTexts.get(line.text)}
              onChange={(value) => setCheck(line.text, value)}
            />
          ))}
        </ul>
      </section>

      <Method
        steps={cooking.instructions}
        original={recipe.instructions}
        foods={cooking.ingredients.filter((text) => !foodLook(text).unknown)}
        note={swaps.length ? <SwapNote swaps={swaps} method={method} /> : null}
      />
      <RecipeChat recipe={cooking} profile={profile} messages={chat} setMessages={setChat} />
    </article>
  );
}
