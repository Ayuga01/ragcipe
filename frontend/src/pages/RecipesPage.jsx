import { useEffect, useState } from 'react';
import { useLocation } from 'react-router-dom';
import GoLink from '../components/GoLink';
import RecipeCollection from '../components/RecipeCollection';
import { api } from '../utils/api';
import { getSessionId } from '../utils/session';

// Cards are dealt once per search, not each time the page is opened.
let lastDealt = null;

function SaveButton({ state, onSave }) {
  const label = { saving: 'Saving…', saved: 'Saved' }[state?.status] || 'Save recipe';
  return (
    <>
      <button
        type="button"
        className="button button--solid"
        disabled={state?.status === 'saving' || state?.status === 'saved'}
        onClick={onSave}
      >
        {label}
      </button>
      {state?.error ? <p className="error" role="alert">{state.error}</p> : null}
    </>
  );
}

export default function RecipesPage({ recipes, ingredients, profile, checks, setChecks, onFind, finding }) {
  const { state } = useLocation();
  const [saves, setSaves] = useState({});
  const [deal] = useState(() => Boolean(state?.search) && state.search !== lastDealt);

  useEffect(() => {
    if (state?.search) lastDealt = state.search;
  }, [state]);

  const save = async ({ id, recipe }) => {
    const update = (next) => setSaves((all) => ({ ...all, [id]: next }));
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

  return (
    <RecipeCollection
      items={recipes.map((recipe) => ({ id: recipe.id, recipe }))}
      basePath="/recipes"
      backLabel="All recipes"
      showMissing
      profile={profile}
      checks={checks}
      setChecks={setChecks}
      deal={deal}
      renderAction={(item) => <SaveButton state={saves[item.id]} onSave={() => save(item)} />}
      head={(
        <div className="page__head">
          <h1>{recipes.length === 1 ? '1 recipe' : `${recipes.length} recipes`} to cook</h1>
          <button type="button" className="button" onClick={onFind} disabled={!ingredients.length || finding}>
            {finding ? 'Finding recipes…' : 'Find recipes again'}
          </button>
        </div>
      )}
    />
  );
}
