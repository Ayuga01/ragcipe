import { useEffect, useState } from 'react';
import { GoogleButton } from '../components/AccountNote';
import Food from '../components/Food';
import GoLink from '../components/GoLink';
import Plate from '../components/Plate';
import { useSavedRecipes } from '../hooks/useSavedRecipes';
import { api } from '../utils/api';
import { recipeTint } from '../utils/foods';
import { recipeTitle } from '../utils/recipe';
import './AccountPage.css';

const MOST_SHOWN = 5;

function More({ count }) {
  return count > MOST_SHOWN ? <p>and {count - MOST_SHOWN} more</p> : null;
}

function SavedCard({ account, shopping }) {
  const { items, problem, retry } = useSavedRecipes({ account, shopping });
  return (
    <section className="tray account account__saved">
      <h2>Saved recipes</h2>
      {items?.length ? (
        <ul>
          {items.slice(0, MOST_SHOWN).map(({ id, recipe }) => (
            <li key={id}>
              <GoLink to={`/saved/${id}`} className="account__recipe">
                <span className="account__plate" style={{ background: recipeTint(recipe) }}>
                  <Plate lines={recipe.ingredients.map((text) => ({ text, ready: true }))} />
                </span>
                {recipeTitle(recipe)}
              </GoLink>
            </li>
          ))}
        </ul>
      ) : null}
      {items ? <More count={items.length} /> : null}
      {items?.length === 0 ? <p>Nothing saved yet. Recipes you save will show here.</p> : null}
      {!items && !problem ? <p role="status">Opening your saved recipes…</p> : null}
      {!items && problem ? (
        <>
          <p className="error" role="alert">{problem}</p>
          <button type="button" className="button" onClick={retry}>Try again</button>
        </>
      ) : null}
      {items?.length ? <GoLink to="/saved" className="button">Open saved recipes</GoLink> : null}
      {items?.length === 0 ? <GoLink to="/recipes" className="button">Go to your recipes</GoLink> : null}
    </section>
  );
}

function ListCard({ items }) {
  const left = items.filter((item) => !item.done);
  return (
    <section className="tray account account__list">
      <h2>Shopping list</h2>
      {left.length ? (
        <ul>
          {left.slice(0, MOST_SHOWN).map((item) => (
            <li key={item.id} className="account__buy">
              <Food name={item.text} />
              <span>{item.text}</span>
            </li>
          ))}
        </ul>
      ) : (
        <p>{items.length ? 'You have everything on your list.' : 'Nothing to buy yet.'}</p>
      )}
      <More count={left.length} />
      <GoLink to="/shopping" className="button">Open shopping list</GoLink>
    </section>
  );
}

/** `children` go between the account and the button that deletes it, which comes last. */
function SignedIn({ account, shopping, children }) {
  const [asking, setAsking] = useState(false);
  const [working, setWorking] = useState('');
  const [error, setError] = useState('');
  const [unsent, setUnsent] = useState(false);

  const run = async (name, action) => {
    setWorking(name);
    setError('');
    try {
      await action();
    } catch (err) {
      setError(err instanceof TypeError ? "The server can't be reached. Try again in a minute." : err.message);
      setWorking('');
    }
  };

  const leave = () => run('leaving', async () => {
    // Signing out clears the list here, so the last changes have to be sent first.
    if (!(await shopping.flush()) && !unsent) {
      setUnsent(true);
      throw new Error('Your latest changes to the shopping list haven’t been sent yet. Check your connection, or sign out and lose them.');
    }
    await account.signOut();
  });
  const remove = () => run('removing', async () => {
    await api.deleteAccount();
    await account.signOut();
  });

  return (
    <>
      <section className="tray account account__you">
        <h1>Your account</h1>
        <p>You’re signed in as <strong>{account.user.email}</strong>.</p>
        <p>Your saved recipes and shopping list are on every device where you sign in. Your diet, allergies and other settings stay on each device.</p>
        <button type="button" className="button" onClick={leave} disabled={Boolean(working)}>
          {working === 'leaving' ? 'Signing out…' : unsent ? 'Sign out anyway' : 'Sign out'}
        </button>
        {error && !asking ? <p className="error" role="alert">{error}</p> : null}
        <p><GoLink to="/privacy">What Ragcipe keeps about you</GoLink></p>
      </section>

      {children}

      <section className="tray account account__delete">
        <h2>Delete account</h2>
        {asking ? (
          <>
            <p>This deletes your account, every saved recipe and your shopping list, on all devices. It can’t be undone.</p>
            <div className="account__actions">
              <button type="button" className="button button--danger" onClick={remove} disabled={Boolean(working)}>
                {working === 'removing' ? 'Deleting…' : 'Delete everything'}
              </button>
              <button type="button" className="button" onClick={() => setAsking(false)} disabled={Boolean(working)}>Keep account</button>
            </div>
          </>
        ) : (
          <button type="button" className="button" onClick={() => setAsking(true)}>Delete account</button>
        )}
        {error && asking ? <p className="error" role="alert">{error}</p> : null}
      </section>
    </>
  );
}

export default function AccountPage({ account, shopping }) {
  const { user } = account;
  useEffect(() => {
    window.scrollTo(0, 0);
  }, [user?.id]);

  const kept = (
    <>
      <ListCard items={shopping.items} />
      <SavedCard account={account} shopping={shopping} />
    </>
  );

  return (
    <div className="page wrap account-page">
      {user ? <SignedIn account={account} shopping={shopping}>{kept}</SignedIn> : (
        <>
          <section className="tray account account__you">
            <h1>{account.busy ? 'Signing you in…' : 'Sign in'}</h1>
            <p>See your saved recipes and shopping list on all your devices. What you saved on this one moves to your account.</p>
            <GoogleButton account={account} />
            <p>You don’t need an account to use Ragcipe. <GoLink to="/privacy">What Ragcipe keeps about you</GoLink></p>
          </section>
          {kept}
        </>
      )}
    </div>
  );
}
