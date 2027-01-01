import { ArrowLeft, Check, Repeat2 } from 'lucide-react';
import GoLink from './GoLink';
import Method from './Method';
import Plate from './Plate';
import RecipeChat from './RecipeChat';
import { foodLook, recipeTint } from '../utils/foods';
import { recipeFacts, recipeOrigin, recipeTitle, shoppingLines } from '../utils/recipe';
import './RecipeDetail.css';

function Ingredient({ line, value, onChange }) {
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
          {swappedFor ? <><del>{line.text}</del> <strong>{swappedFor}</strong></> : line.text}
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

/**
 * One recipe. `checks` maps an ingredient line to true, false or the name of
 * its swap; lines without an entry start ticked only if the cook has them.
 */
export default function RecipeDetail({
  id, recipe, basePath, backLabel, action, checks = {}, setCheck, showMissing = false, profile, chat, setChat,
}) {
  const shopping = shoppingLines(recipe);
  const order = showMissing ? [...shopping].sort((a, b) => b.need - a.need) : shopping;
  const valueOf = (line) => checks[line.text] ?? (showMissing && !line.need);
  const left = shopping.filter((line) => !valueOf(line)).length;
  const onPlate = shopping.map((line) => {
    const value = valueOf(line);
    return { text: typeof value === 'string' ? value : line.text, ready: !showMissing || Boolean(value) };
  });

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
          <p>{recipeOrigin(recipe)}</p>
          {recipe.source_url?.startsWith('https://en.wikibooks.org/') ? (
            <p className="recipe__credit">
              Adapted from the <a href={recipe.source_url} target="_blank" rel="noreferrer">Wikibooks Cookbook</a>
              {' '}under <a href="https://creativecommons.org/licenses/by-sa/4.0/" target="_blank" rel="noreferrer">CC BY-SA 4.0</a>
            </p>
          ) : null}
          <div className="recipe__action">{action}</div>
        </div>
      </header>

      <section className="tray ingredients">
        <div className="method__head">
          <h2>Ingredients</h2>
          {showMissing ? <p role="status">{left ? `${left} to get` : 'You have everything'}</p> : null}
        </div>
        <ul>
          {order.map((line, index) => (
            <Ingredient
              key={`${line.text}-${index}`}
              line={showMissing ? line : { ...line, swaps: [] }}
              value={valueOf(line)}
              onChange={(value) => setCheck(line.text, value)}
            />
          ))}
        </ul>
      </section>

      <Method steps={recipe.instructions} foods={recipe.ingredients.filter((text) => !foodLook(text).unknown)} />
      <RecipeChat recipe={recipe} profile={profile} messages={chat} setMessages={setChat} />
    </article>
  );
}
