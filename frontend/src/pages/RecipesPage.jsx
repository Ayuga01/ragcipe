import { useEffect, useState } from 'react';
import { useLocation } from 'react-router-dom';
import GoLink from '../components/GoLink';
import RecipeCollection from '../components/RecipeCollection';
import { api } from '../utils/api';
import { cookMinutes } from '../utils/recipe';
import { getSessionId } from '../utils/session';

const TIME_LIMITS = { under_15_min: [15, '15 minutes'], under_30_min: [30, '30 minutes'], under_60_min: [60, 'an hour'] };

/** Explains a short list, if it was the time limit that kept it short. */
function fewBecauseOfTime(recipes, profile) {
  const [minutes, label] = TIME_LIMITS[profile.cooking_time] || [];
  if (!minutes || recipes.length > 2 || recipes.some((recipe) => cookMinutes(recipe) > minutes)) return '';
  return `Few recipes with your food are ready in ${label}. Allow more time to see others.`;
}

// Cards are dealt once per search, not each time the page is opened.
let lastDealt = null;

function SaveButton({ state, swapped, waiting, onSave }) {
  const label = waiting
    ? 'Updating steps…'
    : { saving: 'Saving…', saved: 'Saved' }[state?.status] || (swapped ? 'Save with your swaps' : 'Save recipe');
  return (
    <>
      <button
        type="button"
        className="button button--solid"
        disabled={waiting || state?.status === 'saving' || state?.status === 'saved'}
        onClick={onSave}
      >
        {label}
      </button>
      {state?.error ? <p className="error" role="alert">{state.error}</p> : null}
    </>
  );
}

export default function RecipesPage({ recipes, ingredients, profile, checks, setChecks, onSwapsFound, onFind, finding, shopping }) {
  const { state } = useLocation();
  const [saves, setSaves] = useState({});
  const [deal] = useState(() => Boolean(state?.search) && state.search !== lastDealt);

  useEffect(() => {
    if (state?.search) lastDealt = state.search;
  }, [state]);

  const save = async (key, recipe) => {
    const update = (next) => setSaves((all) => ({ ...all, [key]: next }));
    update({ status: 'saving' });
    try {
      await api.saveRecipe(getSessionId(), recipe);
      update({ status: 'saved' });
    } catch (err) {
      update({ error: err.message });
    }
  };

  if (!recipes.length) {
    return (
      <div className="page wrap">
        <div className="tray empty">
          <h1>No recipes yet</h1>
          <p>Put a few ingredients in the pan and Ragcipe will find recipes that use them.</p>
          <GoLink to="/" className="button button--solid">Go to your kitchen</GoLink>
        </div>
      </div>
    );
  }

  const fewNote = fewBecauseOfTime(recipes, profile);

  return (
    <RecipeCollection
      items={recipes.map((recipe) => ({ id: recipe.id, recipe }))}
      basePath="/recipes"
      backLabel="All recipes"
      showMissing
      profile={profile}
      checks={checks}
      setChecks={setChecks}
      ingredients={ingredients.map((item) => item.name)}
      onSwapsFound={onSwapsFound}
      shopping={shopping}
      deal={deal}
      renderAction={({ id, recipe, swaps, waiting }) => {
        // Each set of swaps is a version of its own, so it can be saved too.
        const key = JSON.stringify([id, swaps]);
        return (
          <SaveButton
            state={saves[key]}
            swapped={swaps.length > 0}
            waiting={waiting}
            onSave={() => save(key, recipe)}
          />
        );
      }}
      head={(
        <div className="page__head">
          <h1>{recipes.length === 1 ? '1 recipe' : `${recipes.length} recipes`} to cook</h1>
          <button type="button" className="button" onClick={onFind} disabled={!ingredients.length || finding}>
            {finding ? 'Finding recipes…' : 'Find recipes again'}
          </button>
          {fewNote ? <p className="page__note">{fewNote}</p> : null}
        </div>
      )}
    />
  );
}
