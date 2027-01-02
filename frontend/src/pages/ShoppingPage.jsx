import { useEffect, useState } from 'react';
import { Check, X } from 'lucide-react';
import AccountNote from '../components/AccountNote';
import Food from '../components/Food';
import GoLink from '../components/GoLink';
import { recipeTitle } from '../utils/recipe';
import { byAisle, listText, shoppingItem } from '../utils/shopping';
import './ShoppingPage.css';

function Item({ item, onTick, onRemove }) {
  return (
    <li className="buy" data-done={item.done || undefined}>
      <label>
        <input
          type="checkbox"
          className="visually-hidden"
          checked={item.done}
          onChange={() => onTick(item.id, !item.done)}
        />
        <span className="tickbox"><Check size={16} strokeWidth={4} aria-hidden="true" /></span>
        <Food name={item.text} className="buy__food" />
        <span className="buy__text">
          <span>{item.text}</span>
          {item.from ? <small>for {recipeTitle({ title: item.from })}</small> : null}
        </span>
      </label>
      <button type="button" className="buy__remove" aria-label={`Remove ${item.text}`} onClick={() => onRemove(item.id)}>
        <X size={18} strokeWidth={2.5} aria-hidden="true" />
      </button>
    </li>
  );
}

/** Sends the list to another app or phone, or copies it where the browser can't. */
function SendButton({ items }) {
  const [message, setMessage] = useState('');
  const canShare = typeof navigator.share === 'function';

  const send = async () => {
    setMessage('');
    const text = listText(items);
    try {
      if (canShare) {
        await navigator.share({ text });
      } else {
        await navigator.clipboard.writeText(text);
        setMessage('Copied. Paste it into a message or note.');
      }
    } catch (err) {
      // Closing the share sheet is not a failure.
      if (err.name !== 'AbortError') setMessage(`The list couldn't be ${canShare ? 'sent' : 'copied'}.`);
    }
  };

  return (
    <>
      <button type="button" className="button" onClick={send}>{canShare ? 'Send list' : 'Copy list'}</button>
      <p role="status" className="shopping__message">{message}</p>
    </>
  );
}

export default function ShoppingPage({ shopping, account }) {
  const { items } = shopping;
  const [typed, setTyped] = useState('');
  const { sync } = shopping;
  // Another device may have changed it.
  useEffect(() => {
    sync();
  }, [sync]);
  const left = items.filter((item) => !item.done).length;

  const add = (event) => {
    event.preventDefault();
    shopping.add(typed.split(',').filter((text) => text.trim()).map((text) => shoppingItem(text)));
    setTyped('');
  };

  return (
    <div className="page wrap">
      <div className="page__head">
        <h1>Shopping list</h1>
        {items.length ? <p role="status" className="shopping__left">{left ? `${left} to buy` : 'You have everything'}</p> : null}
      </div>

      <form className="shopping__add" onSubmit={add}>
        <input
          className="field"
          aria-label="Something to buy"
          placeholder="Add something else"
          autoComplete="off"
          enterKeyHint="done"
          maxLength={200}
          value={typed}
          onChange={(event) => setTyped(event.target.value)}
        />
        <button type="submit" className="button button--solid" disabled={!typed.trim()}>Add</button>
      </form>

      {items.length ? (
        <>
          <div className="shopping__aisles">
            {byAisle(items).map(([aisle, found]) => (
              <section key={aisle} className="tray">
                <h2>{aisle}</h2>
                <ul>
                  {found.map((item) => (
                    <Item key={item.id} item={item} onTick={shopping.tick} onRemove={shopping.remove} />
                  ))}
                </ul>
              </section>
            ))}
          </div>
          <div className="shopping__actions">
            {left ? <SendButton items={items} /> : null}
            {left < items.length ? (
              <button type="button" className="button" onClick={shopping.removeTicked}>Clear ticked items</button>
            ) : null}
          </div>
        </>
      ) : (
        <div className="tray empty">
          <h2>Nothing to buy yet</h2>
          <p>Open a recipe and add what you’re missing. {account.user ? 'The list is on all your devices.' : 'The list stays on this device and browser.'}</p>
          <GoLink to="/recipes" className="button button--solid">Go to your recipes</GoLink>
        </div>
      )}
      {account.user && shopping.error ? (
        <p role="status" className="shopping__offline">
          Your other devices can’t see your latest changes yet. They’re kept here and will be sent when the connection is back.
        </p>
      ) : null}
      <AccountNote account={account} />
    </div>
  );
}
