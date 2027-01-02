import { useCallback, useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import GoLink from '../components/GoLink';
import RecipeCollection from '../components/RecipeCollection';
import { api } from '../utils/api';
import { withTransition } from '../utils/motion';
import { getSessionId } from '../utils/session';

export default function SavedPage({ profile, shopping }) {
  const navigate = useNavigate();
  const [items, setItems] = useState(null);
  const [checks, setChecks] = useState({});
  const [error, setError] = useState('');

  const load = useCallback(async () => {
    setError('');
    try {
      const rows = await api.getSavedRecipes(getSessionId());
      setItems(rows.map((row) => ({ id: row.id, recipe: row.recipe_data })));
    } catch (err) {
      setError(err.message);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const remove = async (id) => {
    setError('');
    try {
      await api.deleteSavedRecipe(getSessionId(), id);
      withTransition(() => {
        setItems((current) => current.filter((item) => item.id !== id));
        navigate('/saved', { replace: true });
      });
    } catch (err) {
      setError(`The recipe wasn't removed: ${err.message}`);
    }
  };

  if (!items?.length) {
    return (
      <div className="page wrap">
        <div className="tray empty">
          {items ? (
            <>
              <h1>Nothing saved yet</h1>
              <p>Save a recipe and it will stay here, on this device and browser.</p>
              <GoLink to="/recipes" className="button button--solid">Go to your recipes</GoLink>
            </>
          ) : (
            <>
              <h1>Saved recipes</h1>
              {error ? (
                <>
                  <p className="error" role="alert">{error}</p>
                  <button type="button" className="button" onClick={load}>Try again</button>
                </>
              ) : (
                <p role="status">Opening your saved recipes…</p>
              )}
            </>
          )}
        </div>
      </div>
    );
  }

  return (
    <RecipeCollection
      items={items}
      basePath="/saved"
      backLabel="Saved recipes"
      profile={profile}
      checks={checks}
      setChecks={setChecks}
      shopping={shopping}
      head={<div className="page__head"><h1>Saved recipes</h1></div>}
      renderAction={({ id }) => (
        <>
          <button type="button" className="button" onClick={() => remove(id)}>Remove recipe</button>
          {error ? <p className="error" role="alert">{error}</p> : null}
        </>
      )}
    />
  );
}
