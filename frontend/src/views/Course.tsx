import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { BookOpen, CheckCircle2, Flame, Lock, Play } from 'lucide-react';
import { courseApi, type CoursePath } from '../api/course';
import { unlockAudio } from '../services/lessonAudio';
import { useGamification } from '../hooks/useGamification';

export function Course() {
  const navigate = useNavigate();
  const [course, setCourse] = useState<CoursePath | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [adaptiveError, setAdaptiveError] = useState('');
  const [startingAdaptive, setStartingAdaptive] = useState(false);
  const [reviews, setReviews] = useState<Array<{ skill_key: string; accuracy: number; attempt_count: number; unit_slug: string; unit_title: string }>>([]);
  const { state: game } = useGamification();

  const startAdaptive = async () => {
    setStartingAdaptive(true); setAdaptiveError('');
    try {
      const plan = await courseApi.startAdaptivePractice();
      navigate('/adaptive-practice', { state: { plan } });
    } catch (error) {
      const detail = (error as { response?: { data?: { detail?: string } } }).response?.data?.detail;
      const status = (error as { response?: { status?: number } }).response?.status;
      setAdaptiveError(status === 422
        ? 'Complete a few more lessons so we can choose notes to review and notes you already know.'
        : detail || 'Adaptive practice could not be started.');
    } finally { setStartingAdaptive(false); }
  };

  useEffect(() => {
    courseApi.getPath().then(setCourse).catch(() => setError('Course content could not be loaded.'));
    courseApi.getRecommendedReview().then(setReviews).catch(() => setReviews([]));
  }, []);

  if (error) return <p style={{ color: '#ef4444' }}>{error}</p>;
  if (!course) return <p style={{ color: '#888' }}>Loading your course...</p>;

  return (
    <div style={{ maxWidth: 900, margin: '0 auto' }}>
      <header style={{ marginBottom: 28 }}>
        <h1>{course.title}</h1>
        <button type="button" disabled={startingAdaptive} onClick={() => void startAdaptive()}>{startingAdaptive ? 'Building practice...' : 'Practice your weak notes'}</button>
        {adaptiveError && <p role="status" style={{ color: 'var(--text-secondary)' }}>{adaptiveError}</p>}
      </header>
      {game && <section aria-label="Daily progress" style={{ padding: 16, marginBottom: 24, borderRadius: 12, background: 'var(--bg-card)', border: '1px solid var(--border-color)' }}>
        <div style={{ display: 'flex', gap: 18, flexWrap: 'wrap' }}><span>{game.xp} XP</span><span><Flame size={16} color="#fb923c" /> {game.streak_days} day streak</span></div>
        <h3>Daily quests</h3>
        {game.quests.map(quest => <p key={quest.id} style={{ margin: '6px 0', color: quest.completed ? '#22c55e' : 'var(--text-secondary)' }}>{quest.completed ? '✓' : '•'} {quest.title} · {quest.progress}/{quest.target}</p>)}
      </section>}
      {reviews.length > 0 && <section aria-label="Recommended Review" style={{ padding: 16, marginBottom: 24, borderRadius: 12, background: 'var(--bg-card)', border: '1px solid var(--border-color)' }}>
        <h2>Recommended Review</h2>
        {reviews.map(review => {
          const unit = course.modules.flatMap(module => module.units).find(item => item.slug === review.unit_slug);
          const drill = unit?.lessons.find(lesson => lesson.slug.endsWith('-drills')) ?? unit?.lessons[0];
          return <p key={review.skill_key}>{review.skill_key.replaceAll('_', ' ')} · {Math.round(review.accuracy * 100)}% accuracy
            {drill && <> · <button type="button" onClick={() => navigate(`/course/lessons/${drill.slug}`)}>Review {review.unit_title} drills</button></>}
          </p>;
        })}
      </section>}
      {course.modules.map(module => (
        <section key={module.id} style={{ marginBottom: 28 }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
          {module.units.some(unit => unit.lessons.some(lesson => lesson.status !== 'locked')) ? <BookOpen size={20} /> : <Lock size={20} />}
            <div>
              <h2 style={{ margin: 0 }}>{module.title}</h2>
            </div>
          </div>
          {module.units.map(unit => (
            <div key={unit.id} style={{ display: 'grid', gap: 10, marginTop: 14 }}>
              {unit.lessons.map(lesson => {
                const lessonStatus = lesson.status ?? 'locked';
                const locked = lessonStatus === 'locked';
                return (
                <button
                  key={lesson.id}
                  type="button"
                  disabled={locked}
                  onClick={() => { unlockAudio(); navigate(`/course/lessons/${lesson.slug}`); }}
                  style={{
                    display: 'flex', alignItems: 'center', gap: 12, textAlign: 'left',
                    padding: 16, borderRadius: 12, border: '1px solid var(--border-color)',
                    background: 'var(--bg-card)', color: 'inherit', cursor: locked ? 'not-allowed' : 'pointer',
                    opacity: locked ? 0.55 : 1,
                  }}
                >
                  {locked ? <Lock size={18} /> : lessonStatus === 'completed' ? <CheckCircle2 size={18} color="#22c55e" /> : <Play size={18} />}
                  <span style={{ flex: 1 }}>
                    <strong>{lesson.title}</strong>
                  </span>
                  <span style={{ color: 'var(--text-secondary)', fontSize: 12 }}>{lesson.estimated_time} min</span>
                  {Boolean(lesson.stars) && <span aria-label={`${lesson.stars} stars`} style={{ color: '#fbbf24', letterSpacing: 2 }}>{'★'.repeat(lesson.stars ?? 0)}</span>}
                </button>
                );
              })}
            </div>
          ))}
        </section>
      ))}
    </div>
  );
}
