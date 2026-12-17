import { useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import './course.css';
import { courseApi, type CoursePath } from '../api/course';
import { unlockAudio } from '../services/lessonAudio';
import { coursePathIcon } from '../services/coursePathIcon';
import { PracticeSection } from './Practice';

const stateLabels = {
  locked: 'Locked', available: 'Available', current: 'Up next', passed: 'Passed', completed: 'Passed',
};

export function Course() {
  const navigate = useNavigate();
  const [course, setCourse] = useState<CoursePath | null>(null);
  const [error, setError] = useState(false);
  const [lockedLesson, setLockedLesson] = useState<string | null>(null);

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
    <div className="coursePath">
      <header style={{ marginBottom: 24 }}>
        <h1>{course.title}</h1>
        <Link to={course.continue_target.href} onClick={unlockAudio}>
          {course.continue_target.label}
        </Link>
        {course.placement_available && <p><Link to="/course/placement" onClick={unlockAudio}>Already know some notes? Take the placement check</Link></p>}
      </header>
      {course.review_list.length > 0 && course.continue_target.href !== '/course/review' &&
        <Link to="/course/review" onClick={unlockAudio}>Review skills ({course.review_list.length})</Link>}
      <details><summary>Assignments and songs in progress</summary><PracticeSection /></details>
      {course.modules.flatMap(module => module.units).map(unit => (
        <section key={unit.id} className="courseUnit">
          <h2><small>{unit.passed_count} / {unit.lessons.length}</small>{unit.title}</h2>
          {unit.lessons.map(lesson => {
              const Icon = coursePathIcon[lesson.state];
              const click = () => {
                if (lesson.locked_by) { setLockedLesson(lesson.id); return; }
                unlockAudio();
                navigate(`/course/lessons/${lesson.slug}`);
              };
              return <div key={lesson.id}>
                <button type="button" onClick={click} aria-current={lesson.state === 'current' ? 'step' : undefined}
                  aria-disabled={!!lesson.locked_by}>
                  <Icon aria-hidden="true" />
                  <strong>{lesson.title}</strong>
                  <span>{lesson.placed ? 'Placed' : stateLabels[lesson.state]} {lesson.review_due && '· Review'} {'★'.repeat(lesson.stars ?? 0)}</span>
                </button>
                {lesson.locked_by && lockedLesson === lesson.id && <p role="status">Pass {lesson.locked_by} first.</p>}
              </div>;
            })}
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

    </div>
  );
}
