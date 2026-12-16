import { useCallback, useEffect, useState } from 'react';
import { courseApi, type GamificationState } from '../api/course';
import { useUser } from '../context/UserContext';

export function useGamification() {
  const { profile } = useUser();
  const [state, setState] = useState<GamificationState | null>(null);
  const [error, setError] = useState('');

  const refresh = useCallback(async () => {
    try { setState(await courseApi.getGamification()); setError(''); }
    catch { setError('Your game progress could not be loaded.'); }
  }, []);

  useEffect(() => { if (!profile.coursePreview) void refresh(); }, [refresh, profile.coursePreview]);

  return { state, error, refresh };
}
