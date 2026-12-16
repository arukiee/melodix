import { useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Flame } from 'lucide-react';
import { courseApi, type CoursePath } from '../api/course';
import { unlockAudio } from '../services/lessonAudio';
import { coursePathIcon } from '../services/coursePathIcon';
import { useGamification } from '../hooks/useGamification';
import { PracticeSection } from './Practice';

const stateLabels = {
  locked: 'Locked', available: 'Available', current: 'Up next', passed: 'Passed', completed: 'Passed',
};

export function Course() {
  const navigate = useNavigate();
  const [course, setCourse] = useState<CoursePath | null>(null);
  const [error, setError] = useState(false);
  const [lockedLesson, setLockedLesson] = useState<string | null>(null);
  const { state: game } = useGamification();

  const loadCourse = () => {
    setCourse(null);
    setError(false);
    courseApi.getPath().then(setCourse).catch(() => setError(true));
  };
  useEffect(loadCourse, []);

  if (error) return <section><p role="alert">Your course could not be loaded</p><button onClick={loadCourse}>Retry</button></section>;
  if (!course) return <p role="status">Loading your course…</p>;
  if (course.preview) return (
    <section style={{ maxWidth: 560, margin: '0 auto' }}>
      <h1>{course.title}</h1>
      <h2>{course.modules[0].units[0].title}</h2>
      <p>Meet C4, D4 and E4. See how you’ll find each key by name and sound, then play a three-note pattern.</p>
      <p>This is a read-only preview. Sound, piano keys and scoring aren’t available yet. Your progress stays the same.</p>
      <Link to={course.continue_target.href}>{course.continue_target.label}</Link>
    </section>
  );

  return (
    <div style={{ maxWidth: 900, margin: '0 auto' }}>
      <header style={{ marginBottom: 24 }}>
        <h1>{course.title}</h1>
        <Link to={course.continue_target.href} onClick={unlockAudio}
          style={{ display: 'inline-block', padding: '12px 20px', borderRadius: 10, background: 'var(--accent-primary)', color: 'var(--bg-primary)', fontWeight: 700, textDecoration: 'none' }}>
          {course.continue_target.label}
        </Link>
        {course.placement_available && <p><Link to="/course/placement" onClick={unlockAudio}>Already know some notes? Take the placement check</Link></p>}
      </header>
      {game && <section aria-label="Daily progress" style={{ padding: 16, marginBottom: 24, borderRadius: 12, background: 'var(--bg-card)', border: '1px solid var(--border-color)' }}>
        <div style={{ display: 'flex', gap: 18, flexWrap: 'wrap' }}><span>{game.xp} XP</span><span><Flame size={16} color="#fb923c" /> {game.streak_days} day streak</span></div>
        <h2>Daily quests</h2>
        {game.quests.map(quest => <p key={quest.id} style={{ margin: '6px 0', color: quest.completed ? '#22c55e' : 'var(--text-secondary)' }}>{quest.title} · {quest.progress}/{quest.target}</p>)}
      </section>}
      {course.review_list.length > 0
        ? <section aria-label="Skills to review" style={{ padding: 16, marginBottom: 24, borderRadius: 12, background: 'var(--bg-card)', border: '1px solid var(--border-color)' }}>
            <h2>Skills to review</h2>
            <ul>{course.review_list.map(skill => <li key={skill.skill_key}>{skill.label} · {skill.level} · {skill.answer_count} answers</li>)}</ul>
            {course.continue_target.href !== '/course/review' && <Link to="/course/review" onClick={unlockAudio}>Start review</Link>}
          </section>
        : <p role="status">Nothing to review right now</p>}
      {course.modules.flatMap(module => module.units).map(unit => (
        <section key={unit.id} style={{ marginBottom: 28 }}>
          <h2>{unit.title}</h2>
          <p>{unit.passed_count} of {unit.lessons.length} passed</p>
          {!course.new_learner && unit.lessons.length > 0 && <progress aria-label={`${unit.title} progress`} value={unit.passed_count} max={unit.lessons.length} />}
          <div style={{ display: 'grid', gap: 8, marginTop: 8 }}>
            {unit.lessons.map(lesson => {
              const Icon = coursePathIcon[lesson.state];
              const click = () => {
                if (lesson.locked_by) { setLockedLesson(lesson.id); return; }
                unlockAudio();
                navigate(`/course/lessons/${lesson.slug}`);
              };
              return <div key={lesson.id}>
                <button type="button" onClick={click} aria-current={lesson.state === 'current' ? 'step' : undefined}
                  style={{ display: 'flex', width: '100%', alignItems: 'center', gap: 12, padding: 14, textAlign: 'left', borderRadius: 12, border: '1px solid var(--border-color)', background: 'var(--bg-card)', color: 'inherit' }}>
                  <Icon size={18} aria-hidden="true" />
                  <strong style={{ flex: 1 }}>{lesson.title}</strong>
                  <span>{lesson.placed ? 'Placed' : lesson.state === 'completed' ? 'Completed, try for more stars' : stateLabels[lesson.state]}</span>
                  {Boolean(lesson.stars) && <span aria-label={`${lesson.stars} stars`} style={{ color: '#fbbf24' }}>{'★'.repeat(lesson.stars ?? 0)}</span>}
                  {lesson.review_due && <span style={{ color: '#fbbf24' }}>Review</span>}
                </button>
                {lesson.locked_by && lockedLesson === lesson.id && <p role="status">Pass {lesson.locked_by} first.</p>}
              </div>;
            })}
          </div>
        </section>
      ))}
      {Boolean(course.song_suggestions?.length) && <section aria-label="Songs you can play" style={{ marginBottom: 28 }}>
        <h2>Songs you can play now</h2>
        <div style={{ display: 'grid', gap: 8 }}>
          {course.song_suggestions!.map(song => <div key={song.song_id} style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: 12, padding: 14, borderRadius: 12, border: '1px solid var(--border-color)', background: 'var(--bg-card)' }}>
            <strong style={{ flex: 1 }}>{song.title}</strong>
            <span>{song.difficulty || 'Beginner'}</span>
            <span>Notes: {song.notes.join(', ')}</span>
            {song.ready
              ? <button type="button" onClick={() => { unlockAudio(); navigate(`/studio/${song.song_id}`); }}>Start Practice</button>
              : <span>Needs {song.missing_notes.join(', ')}, which comes later</span>}
          </div>)}
        </div>
      </section>}
      <PracticeSection />
    </div>
  );
}
