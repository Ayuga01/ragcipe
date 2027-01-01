import { readSearch } from './progress';

const API_BASE = import.meta.env.VITE_API_BASE || '/api';

async function parseResponse(response) {
  const payload = await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail = payload.detail || payload.message || response.statusText;
    const error = new Error(typeof detail === 'string' ? detail : JSON.stringify(detail));
    // Refused for asking too often: the message already explains everything.
    error.isLimit = response.status === 429;
    throw error;
  }
  return payload;
}

export const api = {
  detectIngredients: (imageData) =>
    fetch(`${API_BASE}/detect-ingredients`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ image_data: imageData }),
    }).then(parseResponse),

  /** Calls `onStep` with the name of each step as the server starts it. */
  generateRecipes: async (ingredients, dietaryProfile, onStep) => {
    const response = await fetch(`${API_BASE}/generate-recipes`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Accept: 'application/x-ndjson' },
      body: JSON.stringify({ ingredients, dietary_profile: dietaryProfile }),
    });
    // A refused search is answered with ordinary JSON.
    const reports = response.headers.get('content-type')?.includes('x-ndjson');
    return reports ? readSearch(response, onStep) : parseResponse(response);
  },

  recipeChat: (recipe, question, chatHistory, dietaryProfile) =>
    fetch(`${API_BASE}/recipe-chat`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        recipe,
        question,
        chat_history: chatHistory,
        dietary_profile: dietaryProfile,
      }),
    }).then(parseResponse),

  findSwaps: (recipe, ingredients, dietaryProfile) =>
    fetch(`${API_BASE}/find-swaps`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ recipe, ingredients, dietary_profile: dietaryProfile }),
    }).then(parseResponse),

  adaptMethod: (recipe, swaps, dietaryProfile) =>
    fetch(`${API_BASE}/adapt-method`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ recipe, swaps, dietary_profile: dietaryProfile }),
    }).then(parseResponse),

  ingestRecipes: (file, adminToken) => {
    const fd = new FormData();
    fd.append('file', file);
    return fetch(`${API_BASE}/ingest-recipes`, {
      method: 'POST',
      headers: { 'X-Admin-Token': adminToken },
      body: fd,
    }).then(parseResponse);
  },

  getHealth: () => fetch(`${API_BASE}/health`).then(parseResponse),

  getCollectionStats: () =>
    fetch(`${API_BASE}/collection-stats`).then(parseResponse),

  saveRecipe: (sessionId, recipe) =>
    fetch(`${API_BASE}/recipes/save`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ session_id: sessionId, recipe }),
    }).then(parseResponse),

  getSavedRecipes: (sessionId) =>
    fetch(`${API_BASE}/recipes/saved?session_id=${encodeURIComponent(sessionId)}`).then(parseResponse),

  deleteSavedRecipe: (sessionId, recipeId) =>
    fetch(`${API_BASE}/recipes/delete`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ session_id: sessionId, recipe_id: recipeId }),
    }).then(parseResponse),
};
