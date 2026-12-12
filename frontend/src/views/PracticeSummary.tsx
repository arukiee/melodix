import { useNavigate, useParams } from 'react-router-dom';
import { Button } from '../components/Button';
import styles from './PracticeSummary.module.css';

export function PracticeSummary() {
  const navigate = useNavigate();
  const { songId } = useParams<{ songId: string }>();

  return (
    <main className={styles.container}>
      <section className={styles.content}>
        <div className={styles.header}>
          <div className={styles.badge}>Session Complete</div>
          <h1 className={styles.title}>Practice complete</h1>
        </div>
        <div className={styles.actions}>
          {songId && <Button variant="ghost" onClick={() => navigate(`/studio/${songId}`)}>Practice Again</Button>}
          <Button variant="primary" onClick={() => navigate('/dashboard')}>Return to Dashboard</Button>
        </div>
      </section>
    </main>
  );
}
