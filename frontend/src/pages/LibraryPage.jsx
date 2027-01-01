import { useCallback, useEffect, useState } from 'react';
import { api } from '../utils/api';
import './LibraryPage.css';

export default function LibraryPage() {
  const [stats, setStats] = useState(null);
  const [file, setFile] = useState(null);
  const [token, setToken] = useState('');
  const [adding, setAdding] = useState(false);
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');

  const loadStats = useCallback(
    () => api.getCollectionStats().then(setStats).catch(() => setStats(null)),
    [],
  );

  useEffect(() => {
    loadStats();
  }, [loadStats]);

  const addFile = async (event) => {
    event.preventDefault();
    setAdding(true);
    setMessage('');
    setError('');
    try {
      const result = await api.ingestRecipes(file, token);
      setMessage(`Added ${result.chunks_added} entries from ${result.filename}.`);
      await loadStats();
    } catch (err) {
      setError(`The file wasn't added: ${err.message}`);
    } finally {
      setAdding(false);
    }
  };

  return (
    <div className="page wrap"><div className="tray library">
      <h1>Recipe book</h1>
      <p>
        {stats
          ? `${stats.document_count.toLocaleString()} entries. Source: ${stats.persist_directory}.`
          : 'The size of the recipe book is unavailable.'}
      </p>
      <form onSubmit={addFile}>
        <h2>Add recipes</h2>
        <label htmlFor="recipe-file">PDF, text, JSON or CSV file</label>
        <input
          id="recipe-file"
          className="field"
          type="file"
          accept=".pdf,.txt,.json,.csv"
          onChange={(event) => setFile(event.target.files[0] || null)}
        />
        <label htmlFor="admin-token">Admin token</label>
        <input
          id="admin-token"
          className="field"
          type="password"
          autoComplete="off"
          value={token}
          onChange={(event) => setToken(event.target.value)}
        />
        <button type="submit" className="button button--solid" disabled={!file || !token || adding}>
          {adding ? 'Adding recipes…' : 'Add recipes'}
        </button>
        <p role="status">{message}</p>
        {error ? <p className="error" role="alert">{error}</p> : null}
      </form>
    </div></div>
  );
}
