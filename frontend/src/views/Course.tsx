import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { BookOpen, CheckCircle2, Lock, Play } from 'lucide-react';
import { courseApi, type CoursePath } from '../api/course';

export function Course() {
  const navigate = useNavigate();
  const [course, setCourse] = useState<CoursePath | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    courseApi.getPath().then(setCourse).catch(() => setError('Course content could not be loaded.'));
  }, []);

  if (error) return <p style={{ color: '#ef4444' }}>{error}</p>;
  if (!course) return <p style={{ color: '#888' }}>Loading your course...</p>;

  return (
    <div style={{ maxWidth: 900, margin: '0 auto' }}>
      <header style={{ marginBottom: 28 }}>
        <p style={{ color: 'var(--accent-primary)', fontWeight: 700, textTransform: 'uppercase', fontSize: 12 }}>
          Ear-first course
        </p>
        <h1>{course.title}</h1>
        <p style={{ color: 'var(--text-secondary)' }}>{course.description}</p>
      </header>
      {course.modules.map(module => (
        <section key={module.id} style={{ marginBottom: 28 }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
            {module.is_unlocked_by_default ? <BookOpen size={20} /> : <Lock size={20} />}
            <div>
              <h2 style={{ margin: 0 }}>{module.title}</h2>
              <p style={{ color: 'var(--text-secondary)', marginTop: 4 }}>{module.description}</p>
            </div>
          </div>
          {module.units.map(unit => (
            <div key={unit.id} style={{ display: 'grid', gap: 10, marginTop: 14 }}>
              {unit.lessons.map(lesson => (
                <button
                  key={lesson.id}
                  type="button"
                  disabled={!module.is_unlocked_by_default}
                  onClick={() => navigate(`/course/lessons/${lesson.slug}`)}
                  style={{
                    display: 'flex', alignItems: 'center', gap: 12, textAlign: 'left',
                    padding: 16, borderRadius: 12, border: '1px solid var(--border-color)',
                    background: 'var(--bg-card)', color: 'inherit', cursor: module.is_unlocked_by_default ? 'pointer' : 'not-allowed',
                    opacity: module.is_unlocked_by_default ? 1 : 0.55,
                  }}
                >
                  {module.is_unlocked_by_default ? <Play size={18} /> : <Lock size={18} />}
                  <span style={{ flex: 1 }}>
                    <strong>{lesson.title}</strong>
                    <small style={{ display: 'block', color: 'var(--text-secondary)', marginTop: 4 }}>
                      {lesson.learning_goal}
                    </small>
                  </span>
                  <span style={{ color: 'var(--text-secondary)', fontSize: 12 }}>{lesson.estimated_time} min</span>
                  <CheckCircle2 size={18} color="var(--text-muted)" />
                </button>
              ))}
            </div>
          ))}
        </section>
      ))}
    </div>
  );
}
