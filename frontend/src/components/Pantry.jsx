import { useEffect, useRef, useState } from 'react';
import { Camera, Check, Image as ImageIcon, X } from 'lucide-react';
import Food from './Food';
import { SHELVES } from '../utils/foods';
import { prefersStill } from '../utils/motion';
import './Pantry.css';

const EVERYTHING = [...new Set(SHELVES.flatMap(([, foods]) => foods))];

function search(text) {
  const starts = EVERYTHING.filter((food) => food.startsWith(text));
  const contains = EVERYTHING.filter((food) => !food.startsWith(text) && food.includes(text));
  const matches = [...starts, ...contains];
  return (matches.includes(text) ? matches : [...matches.slice(0, 11), text]).slice(0, 12);
}

function PhotoFrame({ photo, frameRef, onClose }) {
  const noteRef = useRef(null);
  useEffect(() => {
    noteRef.current.scrollIntoView({ block: 'nearest', behavior: prefersStill() ? 'auto' : 'smooth' });
  }, [photo.src]);

  return (
    <div ref={noteRef} className="photo" data-status={photo.status} role="status">
      {photo.src ? (
        <div className="photo__frame" ref={frameRef}>
          <img src={photo.src} alt="" />
        </div>
      ) : null}
      <p className={photo.status === 'failed' ? 'error' : undefined}>{photo.message}</p>
      {photo.status === 'reading' ? null : (
        <button type="button" className="icon-button" aria-label="Close photo" onClick={onClose}>
          <X size={18} strokeWidth={2.5} aria-hidden="true" />
        </button>
      )}
    </div>
  );
}

/** Every way to put food in the pan: type it, photograph it, or take it off the shelf. */
export default function Pantry({
  inPan, onAdd, onToggle, photo, photoRef, onPhotoFile, onClosePhoto, onOpenCamera,
}) {
  const [text, setText] = useState('');
  const [shelf, setShelf] = useState(SHELVES[0][0]);
  const fileRef = useRef(null);
  const inputRef = useRef(null);

  const query = text.split(',').pop().trim().toLowerCase();
  const foods = query ? search(query) : SHELVES.find(([label]) => label === shelf)[1];

  const addTyped = (event) => {
    event.preventDefault();
    onAdd(text.split(','), inputRef.current);
    setText('');
  };

  return (
    <section className="tray pantry" aria-label="Add ingredients">
      <form className="pantry__form" onSubmit={addTyped}>
        <input
          ref={inputRef}
          id="ingredient"
          className="field"
          aria-label="Ingredient"
          value={text}
          placeholder="Type an ingredient"
          autoComplete="off"
          autoCapitalize="none"
          enterKeyHint="done"
          onChange={(event) => setText(event.target.value)}
        />
        <button type="submit" className="button button--solid" disabled={!text.trim()}>Add</button>
      </form>

      <div className="pantry__photo-actions">
        <button type="button" className="button" onClick={() => fileRef.current.click()}>
          <ImageIcon size={19} aria-hidden="true" /> Use a photo
        </button>
        <button type="button" className="button" onClick={onOpenCamera}>
          <Camera size={19} aria-hidden="true" /> Open camera
        </button>
        <input
          ref={fileRef}
          type="file"
          accept="image/*"
          hidden
          onChange={(event) => {
            onPhotoFile(event.target.files[0]);
            event.target.value = '';
          }}
        />
      </div>

      {photo ? <PhotoFrame photo={photo} frameRef={photoRef} onClose={onClosePhoto} /> : null}

      <div className="shelf">
        <div className="shelf__tabs" role="group" aria-label="Shelves">
          {SHELVES.map(([label]) => (
            <button
              key={label}
              type="button"
              aria-pressed={!query && shelf === label}
              onClick={() => {
                setShelf(label);
                setText('');
              }}
            >
              {label}
            </button>
          ))}
        </div>
        <ul
          className="shelf__foods"
          key={query ? 'search' : shelf}
          style={{ '--columns': query ? 3 : Math.ceil(foods.length / 4) }}
        >
          {foods.map((name, index) => {
            const used = inPan.has(name);
            return (
              <li key={name} style={{ '--order': index }}>
                <button
                  type="button"
                  aria-pressed={used}
                  draggable={!used}
                  onDragStart={(event) => {
                    event.dataTransfer.setData('application/x-food', name);
                    event.dataTransfer.effectAllowed = 'copy';
                    const art = event.currentTarget.querySelector('svg');
                    event.dataTransfer.setDragImage(art, art.clientWidth / 2, art.clientHeight / 2);
                  }}
                  onClick={(event) => {
                    onToggle(name, event.currentTarget);
                    if (query) setText('');
                  }}
                >
                  <Food name={name} />
                  <span>{name}</span>
                  {used ? <Check className="shelf__check" size={16} strokeWidth={3.5} aria-hidden="true" /> : null}
                </button>
              </li>
            );
          })}
        </ul>
      </div>
    </section>
  );
}
