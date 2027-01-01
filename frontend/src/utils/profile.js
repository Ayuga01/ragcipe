export const DEFAULT_PROFILE = {
  diet_type: 'non-vegetarian',
  cuisines: ['any'],
  protein_preference: 'no_preference',
  calorie_preference: 'no_preference',
  carb_preference: 'no_preference',
  spice_level: 'medium',
  sweetness: 'moderate',
  allergies: ['none'],
  intolerances: ['none'],
  religious_restrictions: ['none'],
  cooking_time: 'no_limit',
  skill_level: 'intermediate',
  serving_size: 2,
  disliked_ingredients: [],
  additional_notes: '',
};

export const DIETS = [
  ['non-vegetarian', 'Anything'],
  ['vegetarian', 'Vegetarian'],
  ['vegan', 'Vegan'],
  ['eggetarian', 'Vegetarian with eggs'],
  ['pescatarian', 'Pescatarian'],
  ['flexitarian', 'Flexitarian'],
];

export const CUISINES = [
  ['any', 'Any'],
  ['indian', 'Indian'],
  ['italian', 'Italian'],
  ['chinese', 'Chinese'],
  ['japanese', 'Japanese'],
  ['mexican', 'Mexican'],
  ['thai', 'Thai'],
  ['mediterranean', 'Mediterranean'],
  ['french', 'French'],
  ['korean', 'Korean'],
  ['american', 'American'],
  ['middle_eastern', 'Middle Eastern'],
  ['african', 'African'],
  ['caribbean', 'Caribbean'],
];

const labelOf = (options, value) => options.find(([id]) => id === value)?.[1];

/** "6 ingredients, vegetarian, Italian" */
export function describeSearch(count, profile) {
  const parts = [`${count} ${count === 1 ? 'ingredient' : 'ingredients'}`];
  if (profile.diet_type !== 'non-vegetarian') {
    parts.push(labelOf(DIETS, profile.diet_type)?.toLowerCase());
  }
  const cuisines = profile.cuisines.filter((id) => id !== 'any');
  if (cuisines.length > 2) parts.push(`${cuisines.length} cuisines`);
  else cuisines.forEach((id) => parts.push(labelOf(CUISINES, id)));
  const allergies = profile.allergies.filter((id) => id !== 'none');
  if (allergies.length) parts.push(`no ${allergies.join(', ').replaceAll('_', ' ')}`);
  return parts.filter(Boolean).join(', ');
}

/** Merge a stored profile over the defaults, ignoring anything malformed. */
export function restoreProfile(stored) {
  const profile = { ...DEFAULT_PROFILE };
  if (stored && typeof stored === 'object') {
    Object.keys(DEFAULT_PROFILE).forEach((key) => {
      const fallback = DEFAULT_PROFILE[key];
      const value = stored[key];
      const sameKind = Array.isArray(fallback)
        ? Array.isArray(value)
        : typeof value === typeof fallback;
      if (sameKind) profile[key] = value;
    });
  }
  return profile;
}
