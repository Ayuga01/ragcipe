import { useCallback, useState } from 'react';
import { api } from '../utils/api';
import { toUploadable } from '../utils/image';

/** Reads the ingredients in a photo. `onFound` gets them as [{ name, confidence }]. */
export function usePhotoReader(onFound) {
  // { src, status: 'reading' | 'done' | 'failed', message }
  const [photo, setPhoto] = useState(null);

  const readPhoto = useCallback(async (src) => {
    setPhoto({ src, status: 'reading', message: 'Looking for ingredients…' });
    try {
      const { ingredients: found = [] } = await api.detectIngredients(src);
      if (found.length) onFound(found);
      setPhoto(
        found.length
          ? { src, status: 'done', message: `Found ${found.length}. Take out anything that's wrong.` }
          : { src, status: 'failed', message: 'No food found in this photo. Try a closer, brighter one.' },
      );
    } catch (err) {
      const reason = err instanceof TypeError ? "the server can't be reached." : err.message;
      setPhoto({ src, status: 'failed', message: err.isLimit ? err.message : `The photo couldn't be read: ${reason}` });
    }
  }, [onFound]);

  const readFile = useCallback(async (file) => {
    if (!file) return;
    try {
      await readPhoto(await toUploadable(file));
    } catch (err) {
      setPhoto({ src: null, status: 'failed', message: err.message });
    }
  }, [readPhoto]);

  return { photo, readPhoto, readFile, closePhoto: useCallback(() => setPhoto(null), []) };
}
