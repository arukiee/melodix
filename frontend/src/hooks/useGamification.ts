import { useCallback, useEffect, useState } from 'react';
import { courseApi, type GamificationState } from '../api/course';

export function useGamification() {
  const [state, setState] = useState<GamificationState | null>(null);
  const [error, setError] = useState('');

  const refresh = useCallback(async () => {
    try { setState(await courseApi.getGamification()); setError(''); }
    catch { setError('Your game progress could not be loaded.'); }
  }, []);

  useEffect(() => { void refresh(); }, [refresh]);

  return { state, error, refresh };
}
