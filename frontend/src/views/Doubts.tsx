import { useEffect, useState } from 'react';
import { doubtsApi, type Doubt } from '../api/classroom';
import { DoubtList } from '../components/DoubtList';

/** Teacher inbox: every student question across the teacher's classes. */
export function Doubts() {
  const [status, setStatus] = useState<'open' | 'all'>('open');
  const [doubts, setDoubts] = useState<Doubt[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setDoubts(null);
    doubtsApi.inbox(status === 'open' ? 'open' : undefined).then(setDoubts)
      .catch(() => setError('Questions could not be loaded. Please try again.'));
  }, [status]);

  const send = async (id: string, body: string) => {
    const updated = await doubtsApi.reply(id, body);
    setDoubts(items => (items ?? []).flatMap(item => item.id !== id ? [item] : status === 'open' ? [] : [updated]));
  };

  return (
    <div style={{ padding: 24, maxWidth: 900 }}>
      <h1 style={{ marginTop: 0 }}>Student questions</h1>
      <div role="group" aria-label="Show" style={{ display: 'flex', gap: 8, marginBottom: 16 }}>
        <button type="button" aria-pressed={status === 'open'} onClick={() => setStatus('open')}>Waiting for you</button>
        <button type="button" aria-pressed={status === 'all'} onClick={() => setStatus('all')}>All</button>
      </div>
      {error ? <p role="alert">{error}</p> : doubts === null ? <p>Loading…</p> :
        <DoubtList doubts={doubts} onSend={send} showStudent replyLabel="Reply to student" />}
    </div>
  );
}
