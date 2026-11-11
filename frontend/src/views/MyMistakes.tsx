import { useEffect, useState } from 'react';
import { Brain, Gauge, Play, Target, type LucideIcon } from 'lucide-react';
import { Button } from '../components/Button';
import { courseApi, type CourseMistakes } from '../api/course';
import { useNavigate } from 'react-router-dom';

export function MyMistakes() {
  const navigate = useNavigate();
  const [data, setData] = useState<CourseMistakes | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    courseApi.getMistakes().then(setData).catch(() => setError('Mistakes could not be loaded.'));
  }, []);

  if (error) return <p style={{ color: '#ef4444' }}>{error}</p>;
  if (!data) return <p style={{ color: 'var(--text-secondary)' }}>Loading your mistakes...</p>;

  return (
    <div style={{ maxWidth: 1000, margin: '0 auto' }}>
      <header style={{ display: 'flex', justifyContent: 'space-between', gap: 20, alignItems: 'flex-end', marginBottom: 28 }}>
        <div>
          <p style={{ color: 'var(--accent-primary)', fontWeight: 700, textTransform: 'uppercase', fontSize: 12 }}>Targeted practice</p>
          <h1>My Mistakes</h1>
          <p style={{ color: 'var(--text-secondary)' }}>Turn the things you miss into the things you know.</p>
        </div>
        <Button onClick={() => navigate('/practice-session')}>
          <Play size={16} /> Practice these
        </Button>
      </header>

      <section style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))', gap: 16, marginBottom: 28 }}>
        {([
          ['Hearing', 'hearing', Brain],
          ['Finding', 'finding', Target],
          ['Speed', 'speed', Gauge],
        ] as Array<[string, string, LucideIcon]>).map(([label, key, Icon]) => {
          const item = data.breakdown[key as string];
          return (
            <div key={key as string} style={{ padding: 20, borderRadius: 14, background: 'var(--bg-card)', border: '1px solid var(--border-color)' }}>
              <Icon size={20} color="var(--accent-primary)" />
              <h3 style={{ margin: '12px 0 4px' }}>{label}</h3>
              <p style={{ color: 'var(--text-secondary)', margin: 0 }}>{item?.count ?? 0} focus attempts</p>
            </div>
          );
        })}
      </section>

      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(300px, 1fr))', gap: 20 }}>
        <section style={{ padding: 20, borderRadius: 14, background: 'var(--bg-card)', border: '1px solid var(--border-color)' }}>
          <h2 style={{ marginTop: 0 }}>Weakest items</h2>
          {data.weak_items.length === 0 ? <p style={{ color: 'var(--text-secondary)' }}>No mistakes yet. Keep practicing to build your map.</p> : (
            <ul style={{ paddingLeft: 20, color: 'var(--text-secondary)' }}>
              {data.weak_items.slice(0, 8).map(item => <li key={item.item_key} style={{ marginBottom: 10 }}><strong style={{ color: 'inherit' }}>{item.item_key}</strong> · {Math.round(item.mastery * 100)}% mastery</li>)}
            </ul>
          )}
        </section>
        <section style={{ padding: 20, borderRadius: 14, background: 'var(--bg-card)', border: '1px solid var(--border-color)' }}>
          <h2 style={{ marginTop: 0 }}>Confusion pairs</h2>
          {data.confusion_pairs.length === 0 ? <p style={{ color: 'var(--text-secondary)' }}>Confusion pairs will appear after a few attempts.</p> : (
            <ul style={{ paddingLeft: 20, color: 'var(--text-secondary)' }}>
              {data.confusion_pairs.slice(0, 8).map(pair => <li key={`${pair.expected}-${pair.answered}`} style={{ marginBottom: 10 }}>You hear <strong>{pair.expected}</strong>, but answer <strong>{pair.answered}</strong> ({pair.count}×)</li>)}
            </ul>
          )}
        </section>
      </div>

      <section style={{ marginTop: 20, padding: 20, borderRadius: 14, background: 'var(--bg-card)', border: '1px solid var(--border-color)' }}>
        <h2 style={{ marginTop: 0 }}>Progress</h2>
        <p style={{ color: 'var(--text-secondary)' }}>Before: {Math.round(data.progress.before * 100)}% · After: {Math.round(data.progress.after * 100)}%</p>
        <div style={{ height: 8, background: 'var(--bg-elevated)', borderRadius: 4 }}>
          <div style={{ height: '100%', width: `${Math.min(100, data.progress.after * 100)}%`, background: 'var(--accent-primary)', borderRadius: 4 }} />
        </div>
      </section>
    </div>
  );
}
