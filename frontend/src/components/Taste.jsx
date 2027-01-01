import { memo, useEffect, useRef, useState } from 'react';
import { ChevronRight, Minus, Plus, X } from 'lucide-react';
import Food from './Food';
import { CUISINES, DEFAULT_PROFILE, DIETS } from '../utils/profile';
import './Taste.css';

const ALLERGIES = [
  ['none', 'None'], ['nuts', 'All nuts'], ['peanuts', 'Peanuts'], ['tree_nuts', 'Tree nuts'],
  ['dairy', 'Dairy'], ['eggs', 'Eggs'], ['soy', 'Soy'], ['wheat', 'Wheat'],
  ['gluten', 'Gluten'], ['shellfish', 'Shellfish'], ['fish', 'Fish'], ['sesame', 'Sesame'],
];
const TIMES = [
  ['under_15_min', 'Under 15 minutes', 90], ['under_30_min', 'Under 30 minutes', 180],
  ['under_60_min', 'Under an hour', 360], ['no_limit', 'Any length', 0],
];
const SPICE = [
  ['no_spice', 'None'], ['mild', 'Mild'], ['medium', 'Medium'], ['spicy', 'Hot'], ['extra_spicy', 'Very hot'],
];
const INTOLERANCES = [
  ['none', 'None'], ['lactose', 'Lactose'], ['gluten', 'Gluten'],
  ['fructose', 'Fructose'], ['histamine', 'Histamine'],
];
const RELIGIOUS = [
  ['none', 'None'], ['halal', 'Halal'], ['kosher', 'Kosher'], ['jain', 'Jain'], ['sattvic', 'Sattvic'],
];
const SWEETNESS = [
  ['savory_only', 'Savoury only'], ['slightly_sweet', 'Slightly sweet'], ['moderate', 'Balanced'],
  ['sweet', 'Sweet'], ['dessert', 'Dessert'],
];
const PROTEIN = [
  ['no_preference', 'Any'], ['low_protein', 'Low'], ['moderate', 'Moderate'], ['high_protein', 'High'],
];
const CALORIES = [
  ['no_preference', 'Any'], ['low_calorie', 'Low'], ['moderate', 'Moderate'], ['high_calorie', 'High'],
];
const CARBS = [
  ['no_preference', 'Any'], ['keto', 'Keto'], ['low_carb', 'Low'], ['moderate', 'Moderate'],
];
const SKILLS = [
  ['beginner', 'Keep it simple'], ['intermediate', 'Comfortable'], ['advanced', 'Up for a challenge'],
];

const MORE_KEYS = [
  'intolerances', 'religious_restrictions', 'sweetness', 'protein_preference', 'calorie_preference',
  'carb_preference', 'skill_level', 'disliked_ingredients', 'additional_notes',
];
const isChanged = (profile, key) =>
  JSON.stringify(profile[key]) !== JSON.stringify(DEFAULT_PROFILE[key]);
const labelsOf = (options, values) =>
  options.filter(([id]) => values.includes(id)).map(([, label]) => label).join(', ');

/** Answers to one question. `neutral` makes it multi-select, cleared by that value. */
function Choices({ name, label, hideLabel = false, options, value, neutral, onChange }) {
  const multiple = neutral !== undefined;

  const pick = (id) => {
    if (!multiple) return onChange(name, id);
    if (id === neutral) return onChange(name, [neutral]);
    const rest = value.filter((item) => item !== neutral && item !== id);
    const next = value.includes(id) ? rest : [...rest, id];
    return onChange(name, next.length ? next : [neutral]);
  };

  return (
    <fieldset className="choices" data-fill={hideLabel || undefined} data-few={options.length < 8 || undefined}>
      <legend className={hideLabel ? 'visually-hidden' : undefined}>{label}</legend>
      {options.map(([id, text]) => (
        <label key={id} className="choice">
          <input
            type={multiple ? 'checkbox' : 'radio'}
            className="visually-hidden"
            name={name}
            checked={multiple ? value.includes(id) : value === id}
            onChange={() => pick(id)}
          />
          <span>{text}</span>
        </label>
      ))}
    </fieldset>
  );
}

/** Options for one setting. They slide over the tray, so the tray never grows. */
function Panel({ title, open, onClose, children }) {
  const doneRef = useRef(null);

  useEffect(() => {
    if (open) doneRef.current.focus({ preventScroll: true });
  }, [open]);

  return (
    <div
      className="taste__panel"
      data-open={open || undefined}
      inert={open ? undefined : ''}
      role="group"
      aria-label={title}
      onKeyDown={(event) => {
        if (event.key === 'Escape') onClose();
      }}
    >
      <div className="taste__head">
        <h2>{title}</h2>
        <button ref={doneRef} type="button" className="button" onClick={onClose}>Done</button>
      </div>
      <div className="taste__options">{children}</div>
    </div>
  );
}

function Dislikes({ items, onChange }) {
  const [text, setText] = useState('');

  const add = (event) => {
    event.preventDefault();
    const names = text.split(',').map((name) => name.trim().toLowerCase()).filter(Boolean);
    if (names.length) onChange('disliked_ingredients', [...new Set([...items, ...names])]);
    setText('');
  };

  return (
    <div className="taste__field">
      <label htmlFor="dislikes">Leave out</label>
      <form onSubmit={add}>
        <input
          id="dislikes"
          className="field"
          value={text}
          placeholder="Cilantro, olives"
          autoComplete="off"
          onChange={(event) => setText(event.target.value)}
        />
        <button type="submit" className="button" disabled={!text.trim()}>Leave out</button>
      </form>
      {items.length ? (
        <ul>
          {items.map((name) => (
            <li key={name}>
              <button
                type="button"
                className="left-out"
                aria-label={`Allow ${name} again`}
                onClick={() => onChange('disliked_ingredients', items.filter((item) => item !== name))}
              >
                {name} <X size={15} strokeWidth={3} aria-hidden="true" />
              </button>
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}

/** Four chillies: tap one for that level, tap the first again for none, or drag across. */
function SpiceMeter({ value, onChange }) {
  const pressRef = useRef(null);

  const levelAt = (event) => {
    const box = event.currentTarget.getBoundingClientRect();
    const top = SPICE.length - 1;
    return Math.min(top, Math.max(0, Math.ceil(((event.clientX - box.left) / box.width) * top)));
  };
  const press = (event) => {
    if (event.button !== 0) return;
    event.currentTarget.setPointerCapture(event.pointerId);
    pressRef.current = { level: levelAt(event), dragged: false };
  };
  const drag = (event) => {
    const level = levelAt(event);
    if (!pressRef.current || level === pressRef.current.level) return;
    pressRef.current = { level, dragged: true };
    onChange(level);
  };
  const release = () => {
    if (pressRef.current && !pressRef.current.dragged) {
      const level = Math.max(1, pressRef.current.level);
      onChange(level === 1 && value === 1 ? 0 : level);
    }
    pressRef.current = null;
  };

  return (
    <div
      className="spice"
      onPointerDown={press}
      onPointerMove={drag}
      onPointerUp={release}
      onPointerCancel={() => { pressRef.current = null; }}
    >
      {SPICE.slice(1).map(([id], index) => (
        <Food key={id} name="chili" data-on={index < value || undefined} />
      ))}
      <input
        id="spice"
        type="range"
        min="0"
        max={SPICE.length - 1}
        value={value}
        aria-valuetext={SPICE[value][1]}
        onChange={(event) => onChange(Number(event.target.value))}
      />
    </div>
  );
}

function Taste({ profile, setProfile }) {
  const [openPanel, setOpenPanel] = useState('');
  const rowsRef = useRef({});
  const lastPanelRef = useRef('');

  // Closing a panel puts the keyboard back on the row that opened it.
  useEffect(() => {
    if (!openPanel && lastPanelRef.current) {
      rowsRef.current[lastPanelRef.current].focus({ preventScroll: true });
    }
    lastPanelRef.current = openPanel;
  }, [openPanel]);

  const set = (key, value) => setProfile((current) => ({ ...current, [key]: value }));
  const anyChanged = Object.keys(DEFAULT_PROFILE).some((key) => isChanged(profile, key));
  const moreChanged = MORE_KEYS.filter((key) => isChanged(profile, key)).length;
  const timeIndex = Math.max(0, TIMES.findIndex(([id]) => id === profile.cooking_time));
  const spiceIndex = Math.max(0, SPICE.findIndex(([id]) => id === profile.spice_level));

  const rows = [
    ['diet', 'Diet', labelsOf(DIETS, [profile.diet_type])],
    ['allergies', 'Allergies', labelsOf(ALLERGIES, profile.allergies)],
    ['cuisine', 'Cuisine', labelsOf(CUISINES, profile.cuisines)],
    ['more', 'More', moreChanged ? `${moreChanged} set` : 'Nutrition, faith, dislikes'],
  ];
  const panel = (key) => ({
    title: rows.find(([id]) => id === key)[1],
    open: openPanel === key,
    onClose: () => setOpenPanel(''),
  });
  const ask = (label, name, options, neutral, hideLabel) => (
    <Choices
      label={label}
      name={name}
      options={options}
      neutral={neutral}
      hideLabel={hideLabel}
      value={profile[name]}
      onChange={set}
    />
  );

  return (
    <section className="tray taste" aria-labelledby="taste-title">
      <div className="taste__main" data-behind={openPanel ? true : undefined}>
        <div className="taste__head">
          <h2 id="taste-title">How you eat</h2>
          {anyChanged ? (
            <button type="button" className="text-button" onClick={() => setProfile(DEFAULT_PROFILE)}>Reset</button>
          ) : null}
        </div>

        <div className="taste__dials">
          <div className="dial">
            <div>
              <label htmlFor="time">Time to cook</label>
              <output htmlFor="time">{TIMES[timeIndex][1]}</output>
            </div>
            <span className="clock" style={{ '--sweep': `${TIMES[timeIndex][2]}deg` }} aria-hidden="true" />
            <input
              id="time"
              type="range"
              min="0"
              max={TIMES.length - 1}
              value={timeIndex}
              aria-valuetext={TIMES[timeIndex][1]}
              onChange={(event) => set('cooking_time', TIMES[event.target.value][0])}
            />
          </div>

          <div className="dial">
            <div>
              <label htmlFor="spice">Spice</label>
              <output htmlFor="spice">{SPICE[spiceIndex][1]}</output>
            </div>
            <SpiceMeter value={spiceIndex} onChange={(level) => set('spice_level', SPICE[level][0])} />
          </div>

          <div className="dial">
            <div><strong id="servings">Servings</strong></div>
            <div className="stepper" role="group" aria-labelledby="servings">
              <button
                type="button"
                className="icon-button"
                aria-label="Fewer servings"
                disabled={profile.serving_size <= 1}
                onClick={() => set('serving_size', profile.serving_size - 1)}
              >
                <Minus size={18} strokeWidth={3} aria-hidden="true" />
              </button>
              <output key={profile.serving_size}>{profile.serving_size}</output>
              <button
                type="button"
                className="icon-button"
                aria-label="More servings"
                disabled={profile.serving_size >= 12}
                onClick={() => set('serving_size', profile.serving_size + 1)}
              >
                <Plus size={18} strokeWidth={3} aria-hidden="true" />
              </button>
            </div>
          </div>
        </div>

        <div className="taste__rows">
          {rows.map(([key, label, value]) => (
            <button
              key={key}
              type="button"
              ref={(element) => {
                rowsRef.current[key] = element;
              }}
              onClick={() => setOpenPanel(key)}
            >
              <strong>{label}</strong>
              <span>{value}</span>
              <ChevronRight size={20} strokeWidth={2.5} aria-hidden="true" />
            </button>
          ))}
        </div>
      </div>

      <Panel {...panel('diet')}>
        {ask('Diet', 'diet_type', DIETS, undefined, true)}
      </Panel>
      <Panel {...panel('allergies')}>
        <p className="taste__note">Recipes, swaps and answers are checked against these, but mistakes can happen. Always read the label.</p>
        {ask('Allergies', 'allergies', ALLERGIES, 'none', true)}
      </Panel>
      <Panel {...panel('cuisine')}>
        {ask('Cuisine', 'cuisines', CUISINES, 'any', true)}
      </Panel>
      <Panel {...panel('more')}>
        {ask('Intolerances', 'intolerances', INTOLERANCES, 'none')}
        {ask('Religious diet', 'religious_restrictions', RELIGIOUS, 'none')}
        {ask('Sweetness', 'sweetness', SWEETNESS)}
        {ask('Protein', 'protein_preference', PROTEIN)}
        {ask('Calories', 'calorie_preference', CALORIES)}
        {ask('Carbs', 'carb_preference', CARBS)}
        {ask('Cooking skill', 'skill_level', SKILLS)}
        <Dislikes items={profile.disliked_ingredients} onChange={set} />
        <div className="taste__field">
          <label htmlFor="notes">Anything else</label>
          <textarea
            id="notes"
            className="field"
            placeholder="Pregnant, so no raw fish"
            value={profile.additional_notes}
            onChange={(event) => set('additional_notes', event.target.value)}
          />
        </div>
      </Panel>
    </section>
  );
}

export default memo(Taste);
