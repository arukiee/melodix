import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { motion, AnimatePresence } from 'framer-motion';
import { ChevronRight, ArrowRight, Loader2, Music } from 'lucide-react';
import { Button } from '../components/Button';
import type { AccountType } from '../context/UserContext';
import { useUser } from '../context/UserContext';
import styles from './Onboarding.module.css';

const NEVER_PLAYED = 'I’ve never played before';
const NO_PIANO = 'I don’t have a piano or keyboard';

const STUDENT_STEPS = ['account', 'experience', 'piano', 'genres', 'goal', 'placement'] as const;
const TEACHER_STEPS = ['account', 'experience', 'genres', 'goal'] as const;
type Step = typeof STUDENT_STEPS[number] | typeof TEACHER_STEPS[number];

interface Choice { title: string; description?: string }

function Options({ choices, selected, onSelect, multi = false, label }: {
  choices: Choice[]; selected: string[]; onSelect: (title: string) => void; multi?: boolean; label: string;
}) {
  return <div role="group" aria-label={label} className={multi ? styles.optionsGridMulti : styles.optionsGrid}>
    {choices.map(choice => {
      const isSelected = selected.includes(choice.title);
      return <button key={choice.title} type="button" aria-pressed={isSelected}
        className={`${styles.optionCard} ${isSelected ? styles.selected : ''}`} onClick={() => onSelect(choice.title)}>
        <span className={styles.optionTitle}>{isSelected ? '✓ ' : ''}{choice.title}</span>
        {choice.description && <span className={styles.optionDescription}>{choice.description}</span>}
      </button>;
    })}
  </div>;
}

export function Onboarding() {
  const navigate = useNavigate();
  const { profile, completeOnboarding } = useUser();
  const [index, setIndex] = useState(-1); // -1 = welcome screen
  const [saving, setSaving] = useState(false);
  const [accountType, setAccountType] = useState<AccountType | null>(null);
  const [experience, setExperience] = useState<string | null>(null);
  const [piano, setPiano] = useState<string | null>(null);
  const [genres, setGenres] = useState<string[]>([]);
  const [goal, setGoal] = useState<string | null>(null);
  const [placement, setPlacement] = useState<boolean | null>(null);

  useEffect(() => {
    if (profile.isOnboardingComplete && !saving) navigate(profile.role === 'TEACHER' ? '/teacher' : '/dashboard');
  }, [profile.isOnboardingComplete, profile.role, navigate, saving]);

  const isTeacher = accountType === 'teacher';
  // Placement is offered only to students who have played before; it is never required.
  const steps: Step[] = isTeacher ? [...TEACHER_STEPS]
    : STUDENT_STEPS.filter(step => step !== 'placement' || (!profile.coursePreview && experience !== null && experience !== NEVER_PLAYED));
  const step = steps[index];

  const finish = async () => {
    setSaving(true);
    const type = accountType || 'student';
    await completeOnboarding(type, {
      pianoExperience: experience || '',
      favoriteGenres: genres,
      dailyPracticeGoal: goal || '',
      defaultInstrument: isTeacher ? '' : piano === NO_PIANO ? 'On-screen piano' : piano || '',
      metronomeVolume: 80,
    }, isTeacher ? {} : { piano_access: piano, uses_on_screen_piano: piano === NO_PIANO });
    if (type === 'teacher') navigate('/teacher');
    else if (placement && !profile.coursePreview) navigate('/course/placement');
    else navigate('/dashboard');
  };

  const canProceed = (): boolean => {
    switch (step) {
      case 'account': return accountType !== null;
      case 'experience': return experience !== null;
      case 'piano': return piano !== null;
      case 'genres': return genres.length > 0;
      case 'goal': return goal !== null;
      case 'placement': return placement !== null;
      default: return false;
    }
  };
  const next = () => (index === steps.length - 1 ? void finish() : setIndex(value => value + 1));

  const screen = (key: string, title: string, body: React.ReactNode, note?: string) => (
    <motion.div key={key} initial={{ opacity: 0, x: 20 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0, x: -20 }}>
      <div className={styles.header}>
        <h1 className={styles.title}>{title}</h1>
        {note && <p className={styles.optionDescription}>{note}</p>}
      </div>
      {body}
    </motion.div>
  );

  const render = () => {
    switch (step) {
      case 'account': return screen('account', 'Choose account type', <Options label="Account type"
        choices={[
          { title: 'Student', description: 'I want to learn piano.' },
          { title: 'Teacher', description: 'I want to teach and manage students.' },
          { title: 'Both', description: 'I’ll be learning and teaching.' },
        ]}
        selected={accountType ? [accountType[0].toUpperCase() + accountType.slice(1)] : []}
        onSelect={title => setAccountType(title.toLowerCase() as AccountType)} />);
      case 'experience': return screen('experience', isTeacher ? 'Target student level' : 'Your piano experience', <Options label="Experience"
        choices={(isTeacher
          ? ['Beginner Students', 'Intermediate Students', 'Advanced Students', 'All Skill Levels'].map(title => ({ title }))
          : [
            { title: NEVER_PLAYED, description: 'Start from the very first note.' },
            { title: 'Beginner', description: 'I know a few notes.' },
            { title: 'Intermediate', description: 'I can play simple songs with both hands.' },
            { title: 'Advanced', description: 'I can read sheet music.' },
          ])}
        selected={experience ? [experience] : []} onSelect={setExperience} />);
      case 'piano': return screen('piano', 'Do you have a piano?', <Options label="Piano access"
        choices={[
          { title: 'I have an acoustic piano' },
          { title: 'I have a keyboard or digital piano' },
          { title: NO_PIANO, description: 'No problem. You can learn everything on the on-screen piano.' },
        ]}
        selected={piano ? [piano] : []} onSelect={setPiano} />,
        'Every lesson uses the on-screen piano. Play it with your mouse, touch, or your computer keyboard.');
      case 'genres': {
        const list = isTeacher
          ? ['Classical Piano', 'Modern & Jazz', 'Sight Reading', 'Music Theory', 'Pop Accompaniment', 'Technique Drills']
          : ['Classical', 'Pop', 'Anime', 'Movie Soundtracks', 'Game Music', 'Jazz', 'Worship', 'Original Songs'];
        return screen('genres', isTeacher ? 'Teaching focus' : 'What would you like to play?', <Options label="Genres" multi
          choices={list.map(title => ({ title }))} selected={genres}
          onSelect={title => setGenres(previous => previous.includes(title) ? previous.filter(item => item !== title) : [...previous, title])} />,
          'Pick as many as you like.');
      }
      case 'goal': return screen('goal', isTeacher ? 'Studio roster size' : 'Daily practice goal', <Options label="Daily goal"
        choices={(isTeacher ? ['1–5 Students', '5–15 Students', '15–30 Students', '30+ Students'] : ['10 minutes', '20 minutes', '30 minutes', '45 minutes', '60+ minutes']).map(title => ({ title }))}
        selected={goal ? [goal] : []} onSelect={setGoal} />);
      case 'placement': return screen('placement', 'Skip what you already know?', <Options label="Placement check"
        choices={[
          { title: 'Yes, take the note check', description: 'A short check of the notes and rhythms in Section 1. You start at the first one you miss.' },
          { title: 'No, start from Unit 1', description: 'You can take the check later from the Course page.' },
        ]}
        selected={placement === null ? [] : [placement ? 'Yes, take the note check' : 'No, start from Unit 1']}
        onSelect={title => setPlacement(title.startsWith('Yes'))} />);
      default: return null;
    }
  };

  return (
    <div className={styles.container}>
      <div className={styles.glow} />
      <main className={styles.card}>
        {index >= 0 && (
          <div className={styles.stepper} style={{ position: 'absolute', top: '32px', left: '50%', transform: 'translateX(-50%)' }}
            aria-label={`Step ${index + 1} of ${steps.length}`} role="img">
            {steps.map((name, i) => <div key={name} className={`${styles.stepDot} ${index === i ? styles.active : ''}`} />)}
          </div>
        )}
        <div style={{ flex: 1 }}>
          <AnimatePresence mode="wait">
            {index < 0
              ? <motion.div key="welcome" initial={{ opacity: 0, x: 20 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0, x: -20 }}
                  className={styles.header} style={{ marginTop: '48px' }}>
                  <Music size={48} color="var(--accent-primary)" style={{ marginBottom: '24px' }} aria-hidden="true" />
                  <h1 className={styles.title}>Welcome to Melodix</h1>
                  <Button variant="primary" onClick={() => setIndex(0)} style={{ padding: '16px 32px', fontSize: '16px' }}>
                    Get Started <ArrowRight size={20} style={{ marginLeft: '8px' }} />
                  </Button>
                </motion.div>
              : render()}
          </AnimatePresence>
        </div>
        {index >= 0 && (
          <div className={styles.actions}>
            <Button variant="ghost" onClick={() => setIndex(value => value - 1)} disabled={saving}>Back</Button>
            <Button variant="primary" onClick={next} disabled={!canProceed() || saving}>
              {saving ? <><Loader2 size={16} className="spin" /> Saving…</> : index === steps.length - 1 ? 'Finish' : 'Continue'}
              {!saving && <ChevronRight size={16} style={{ marginLeft: '4px' }} />}
            </Button>
          </div>
        )}
      </main>
    </div>
  );
}
