import { Suspense, lazy, useCallback, useEffect, useLayoutEffect, useState } from 'react';
import { Navigate, Route, Routes, useLocation, useNavigate } from 'react-router-dom';
import AccountLink from './components/AccountLink';
import GoLink from './components/GoLink';
import PageGuard from './components/PageGuard';
import { useAccount } from './hooks/useAccount';
import { useShopping } from './hooks/useShopping';
import KitchenPage from './pages/KitchenPage';
import { api } from './utils/api';
import { loadPart } from './utils/loadPart';
import { withTransition } from './utils/motion';
import { restoreProfile } from './utils/profile';
import { leaveSplash } from './utils/splash';
import { useStoredState } from './utils/storage';

const loadRecipesPage = () => import('./pages/RecipesPage');
const loadSavedPage = () => import('./pages/SavedPage');
const loadShoppingPage = () => import('./pages/ShoppingPage');
const loadLibraryPage = () => import('./pages/LibraryPage');
const RecipesPage = lazy(() => loadPart(loadRecipesPage));
const SavedPage = lazy(() => loadPart(loadSavedPage));
const ShoppingPage = lazy(() => loadPart(loadShoppingPage));
const LibraryPage = lazy(() => loadPart(loadLibraryPage));
const AccountPage = lazy(() => loadPart(() => import('./pages/AccountPage')));
const PrivacyPage = lazy(() => loadPart(() => import('./pages/PrivacyPage')));

/** Download a page before it is opened, so the change can animate. Opening it deals with failures. */
const prepare = (load) => load?.().catch(() => {});

// The server refuses more than this in one search.
const MAX_INGREDIENTS = 40;

const SHOW_LIBRARY = import.meta.env.DEV || import.meta.env.VITE_ENABLE_ADMIN === 'true';

const restoreList = (stored) => (Array.isArray(stored) ? stored : []);
const restoreIngredients = (stored) =>
  restoreList(stored).filter((item) => typeof item?.name === 'string' && item.name);
const restoreRecipes = (stored) =>
  restoreList(stored).filter((recipe) => recipe?.id && Array.isArray(recipe.ingredients));

const restoreChecks = (stored) => (stored && typeof stored === 'object' ? stored : {});

const PAGES = [
  ['/', 'Kitchen'],
  ['/recipes', 'Recipes', loadRecipesPage],
  ['/saved', 'Saved', loadSavedPage],
  ['/shopping', 'List', loadShoppingPage],
  ...(SHOW_LIBRARY ? [['/library', 'Library', loadLibraryPage]] : []),
];

function ScrollToTop() {
  const { pathname } = useLocation();
  useLayoutEffect(() => {
    window.scrollTo(0, 0);
  }, [pathname]);
  return null;
}

export default function App() {
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const [ingredients, setIngredients] = useStoredState('ingredients', restoreIngredients);
  const [profile, setProfile] = useStoredState('profile', restoreProfile, 'chefai_dietary_profile');
  const [recipes, setRecipes] = useStoredState('recipes', restoreRecipes);
  const [checks, setChecks] = useStoredState('checks', restoreChecks);
  const account = useAccount();
  const shopping = useShopping(account);
  const toBuy = shopping.items.filter((item) => !item.done).length;
  const [finding, setFinding] = useState(false);
  const [steps, setSteps] = useState([]); // the search steps started so far
  const [error, setError] = useState('');

  useEffect(() => {
    leaveSplash();
  }, []);

  // The hosted server sleeps when idle, so wake it while the user is choosing food.
  useEffect(() => {
    api.getHealth().catch(() => {});
    // Ready before the first click, so page changes can animate.
    prepare(loadRecipesPage);
    prepare(loadSavedPage);
    prepare(loadShoppingPage);
  }, []);

  const keepSwaps = useCallback((id, substitutions) => {
    setRecipes((all) => all.map((recipe) => (
      recipe.id === id ? { ...recipe, substitutions, swapsFound: true } : recipe
    )));
  }, [setRecipes]);

  const addIngredients = useCallback((items) => {
    setError('');
    setIngredients((current) => {
      const names = new Set(current.map((item) => item.name));
      const added = [];
      items.forEach(({ name, confidence = null }) => {
        const clean = name.trim().toLowerCase();
        if (!clean || names.has(clean)) return;
        names.add(clean);
        added.push({ name: clean, confidence });
      });
      return added.length ? [...current, ...added] : current;
    });
  }, [setIngredients]);

  const removeIngredient = useCallback(
    (name) => setIngredients((current) => current.filter((item) => item.name !== name)),
    [setIngredients],
  );
  const clearIngredients = useCallback(() => setIngredients([]), [setIngredients]);

  const findRecipes = async () => {
    if (ingredients.length > MAX_INGREDIENTS) {
      if (pathname !== '/') withTransition(() => navigate('/'));
      setError(`A search can use up to ${MAX_INGREDIENTS} ingredients. Take ${ingredients.length - MAX_INGREDIENTS} out of the pan.`);
      return;
    }
    setFinding(true);
    setSteps([]);
    setError('');
    if (pathname !== '/') withTransition(() => navigate('/'));
    try {
      const response = await api.generateRecipes(
        ingredients.map((item) => item.name),
        profile,
        (step) => setSteps((started) => [...started, step]),
      );
      const found = (response.recipes || []).map((recipe) => ({ ...recipe, id: crypto.randomUUID() }));
      if (!found.length) {
        setError('No recipes matched. Add more ingredients, or allow more cuisines or cooking time.');
        setFinding(false);
        return;
      }
      await prepare(loadRecipesPage);
      withTransition(() => {
        // Here rather than sooner, so the button doesn't flash up before the page changes.
        setFinding(false);
        setRecipes(found);
        setChecks({});
        // Stay put if they have wandered off to another page meanwhile.
        if (window.location.pathname === '/') navigate('/recipes', { state: { search: found[0].id } });
      });
    } catch (err) {
      setError(
        err instanceof TypeError
          ? "Ragcipe's server can't be reached. Check your connection and try again in a minute."
          : err.isLimit ? err.message : `The search failed: ${err.message}`,
      );
      setFinding(false);
    }
  };

  return (
    <>
      <ScrollToTop />
      <header className="site-header wrap">
        <GoLink to="/" className="wordmark">Ragcipe</GoLink>
        <nav className="site-nav" aria-label="Main">
          {PAGES.map(([path, label, load]) => {
            const current = path === '/' ? pathname === '/' : pathname.startsWith(path);
            return (
              <GoLink key={path} to={path} aria-current={current ? 'page' : undefined} onMouseEnter={() => prepare(load)} onFocus={() => prepare(load)}>
                {label}
                {path === '/shopping' && toBuy ? (
                  <span key={toBuy} className="site-nav__count">{toBuy}<span className="visually-hidden"> to buy</span></span>
                ) : null}
              </GoLink>
            );
          })}
        </nav>
        {account.on ? <AccountLink account={account} current={pathname === '/account'} /> : null}
      </header>

      <main>
        <PageGuard page={pathname}>
          <Suspense fallback={null}>
            <Routes>
              <Route
                path="/"
                element={
                  <KitchenPage
                    ingredients={ingredients}
                    addIngredients={addIngredients}
                    removeIngredient={removeIngredient}
                    clearIngredients={clearIngredients}
                    profile={profile}
                    setProfile={setProfile}
                    onFind={findRecipes}
                    finding={finding}
                    steps={steps}
                    error={error}
                  />
                }
              />
              <Route
                path="/recipes/:recipeId?"
                element={
                  <RecipesPage
                    profile={profile}
                    recipes={recipes}
                    ingredients={ingredients}
                    checks={checks}
                    setChecks={setChecks}
                    onSwapsFound={keepSwaps}
                    onFind={findRecipes}
                    finding={finding}
                    shopping={shopping}
                  />
                }
              />
              <Route path="/saved/:recipeId?" element={<SavedPage profile={profile} shopping={shopping} account={account} />} />
              <Route path="/shopping" element={<ShoppingPage shopping={shopping} account={account} />} />
              {account.on ? <Route path="/account" element={<AccountPage account={account} shopping={shopping} />} /> : null}
              <Route path="/privacy" element={<PrivacyPage />} />
              <Route path="/library" element={<LibraryPage />} />
              <Route path="*" element={<Navigate to="/" replace />} />
            </Routes>
          </Suspense>
        </PageGuard>
      </main>
    </>
  );
}
