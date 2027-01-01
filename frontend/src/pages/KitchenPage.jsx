import { Suspense, lazy, useCallback, useEffect, useRef, useState } from 'react';
import Pan from '../components/Pan';
import Pantry from '../components/Pantry';
import Taste from '../components/Taste';
import { usePhotoReader } from '../hooks/usePhotoReader';
import { prefersStill } from '../utils/motion';
import { describeSearch } from '../utils/profile';
import './KitchenPage.css';

const CameraDialog = lazy(() => import('../components/CameraDialog'));
const SLOW_AFTER_MS = 35_000;
const UNDO_MS = 6_000;

const middleOf = (element) => {
  const box = element.getBoundingClientRect();
  return { x: box.left + box.width / 2, y: box.top + box.height / 2 };
};
const isFileDrag = (event) => event.dataTransfer.types.includes('Files');

/** Says what the pan is doing, and how long a slow search may take. */
function Cooking() {
  const [slow, setSlow] = useState(false);
  useEffect(() => {
    const timer = setTimeout(() => setSlow(true), SLOW_AFTER_MS);
    return () => clearTimeout(timer);
  }, []);
  return slow
    ? 'Still going. The server sleeps when nobody is using it and can take two minutes to wake up.'
    : 'Checking the recipe book and the web. This usually takes about 20 seconds.';
}

export default function KitchenPage({
  ingredients, addIngredients, removeIngredient, clearIngredients, profile, setProfile, onFind, finding, error,
}) {
  const [cameraOpen, setCameraOpen] = useState(false);
  const [dropping, setDropping] = useState(false);
  const [takenOut, setTakenOut] = useState(null);
  const launchRef = useRef(null); // where on screen the next foods fly in from
  const photoRef = useRef(null);
  const panRef = useRef(null);
  const stageRef = useRef(null);

  const addFoundInPhoto = useCallback((found) => {
    if (photoRef.current) launchRef.current = middleOf(photoRef.current);
    addIngredients(found);
  }, [addIngredients]);
  const { photo, readPhoto, readFile, closePhoto } = usePhotoReader(addFoundInPhoto);

  useEffect(() => {
    if (!takenOut) return undefined;
    const timer = setTimeout(() => setTakenOut(null), UNDO_MS);
    return () => clearTimeout(timer);
  }, [takenOut]);

  // On a phone the pan may be off screen when the search starts.
  useEffect(() => {
    if (finding) stageRef.current.scrollIntoView({ block: 'nearest', behavior: prefersStill() ? 'auto' : 'smooth' });
  }, [finding]);

  const inPan = new Set(ingredients.map((item) => item.name));

  const addFrom = (names, element) => {
    launchRef.current = middleOf(element);
    addIngredients(names.map((name) => ({ name })));
  };

  const takeOut = (name) => {
    setTakenOut({ label: name, items: ingredients.filter((item) => item.name === name) });
    removeIngredient(name);
  };

  const emptyPan = () => {
    setTakenOut({ label: 'everything', items: ingredients });
    clearIngredients();
  };

  return (
    <div
      className="kitchen wrap"
      data-dropping={dropping || undefined}
      onDragOver={(event) => {
        if (!isFileDrag(event)) return;
        event.preventDefault();
        setDropping(true);
      }}
      onDragLeave={(event) => {
        if (!event.currentTarget.contains(event.relatedTarget)) setDropping(false);
      }}
      onDrop={(event) => {
        event.preventDefault();
        setDropping(false);
        if (isFileDrag(event)) readFile(event.dataTransfer.files[0]);
      }}
    >
      <h1>What&rsquo;s in your kitchen?</h1>

      <div className="stage" ref={stageRef}>
        <Pan
          ingredients={ingredients}
          launchRef={launchRef}
          controlRef={panRef}
          cooking={finding}
          onRemove={takeOut}
          onDropFood={(name, point) => {
            launchRef.current = point;
            addIngredients([{ name }]);
          }}
        >
          <strong>Your pan is empty</strong>
          <p>Tap a food on the shelf, type one, or drop in a photo.</p>
        </Pan>

        <div className="stage__tools">
          {ingredients.length && !finding ? (
            <>
              <button type="button" className="text-button" onClick={() => panRef.current.shake()}>Shake the pan</button>
              <button type="button" className="text-button" onClick={emptyPan}>Empty the pan</button>
            </>
          ) : null}
          <p role="status">
            {takenOut && !finding ? (
              <>
                Took out {takenOut.label}.{' '}
                <button
                  type="button"
                  className="text-button"
                  onClick={(event) => {
                    launchRef.current = middleOf(event.currentTarget);
                    addIngredients(takenOut.items);
                    setTakenOut(null);
                  }}
                >
                  Undo
                </button>
              </>
            ) : null}
          </p>
        </div>
      </div>

      <div className="order" data-finding={finding || undefined}>
        <p role={error ? 'alert' : 'status'} className={error && !finding ? 'error' : undefined}>
          {finding ? <Cooking /> : error || (
            ingredients.length ? describeSearch(ingredients.length, profile) : 'Add an ingredient to start.'
          )}
        </p>
        <button
          type="button"
          className="button order__button"
          disabled={!ingredients.length || finding}
          onClick={onFind}
        >
          {finding ? 'Finding recipes…' : 'Find recipes'}
        </button>
      </div>

      <Pantry
        inPan={inPan}
        onAdd={addFrom}
        onToggle={(name, element) => (inPan.has(name) ? takeOut(name) : addFrom([name], element))}
        photo={photo}
        photoRef={photoRef}
        onPhotoFile={readFile}
        onClosePhoto={closePhoto}
        onOpenCamera={() => setCameraOpen(true)}
      />
      <Taste profile={profile} setProfile={setProfile} />

      {cameraOpen ? (
        <Suspense fallback={null}>
          <CameraDialog
            onClose={() => setCameraOpen(false)}
            onCapture={(src) => {
              setCameraOpen(false);
              readPhoto(src);
            }}
          />
        </Suspense>
      ) : null}
    </div>
  );
}
