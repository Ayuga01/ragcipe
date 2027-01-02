import { useEffect, useState } from 'react';
import { GoogleButton } from '../components/AccountNote';
import GoLink from '../components/GoLink';
import { api } from '../utils/api';
import './AccountPage.css';

function SignedIn({ account, shopping }) {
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
    <div className="tray account">
      <h1>Your account</h1>
      <p>You’re signed in as <strong>{account.user.email}</strong>. Your saved recipes and shopping list are on every device where you sign in.</p>
      <p>Your diet, allergies and other settings stay on each device.</p>
      <div className="account__actions">
        <GoLink to="/saved" className="button">Saved recipes</GoLink>
        <GoLink to="/shopping" className="button">Shopping list</GoLink>
        <button type="button" className="button" onClick={leave} disabled={Boolean(working)}>
          {working === 'leaving' ? 'Signing out…' : unsent ? 'Sign out anyway' : 'Sign out'}
        </button>
      </div>
      {error && !asking ? <p className="error" role="alert">{error}</p> : null}
      <p><GoLink to="/privacy">What Ragcipe keeps about you</GoLink></p>

      <section className="account__delete">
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
    </div>
  );
}

export default function AccountPage({ account, shopping }) {
  const { user } = account;
  useEffect(() => {
    window.scrollTo(0, 0);
  }, [user?.id]);

  return (
    <div className="page wrap">
      {user ? <SignedIn account={account} shopping={shopping} /> : (
        <div className="tray account">
          <h1>{account.busy ? 'Signing you in…' : 'Sign in'}</h1>
          <p>See your saved recipes and shopping list on all your devices. What you saved on this one moves to your account.</p>
          <GoogleButton account={account} />
          <p>You don’t need an account to use Ragcipe. <GoLink to="/privacy">What Ragcipe keeps about you</GoLink></p>
        </div>
      )}
    </div>
  );
}
