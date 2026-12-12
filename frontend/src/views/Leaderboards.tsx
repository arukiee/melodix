import styles from './Leaderboards.module.css';

export function Leaderboards() {
  return (
    <main className={styles.container}>
      <h1 className={styles.title}>Leaderboards</h1>
      <p role="status" style={{ color: 'var(--text-secondary)' }}>No leaderboard data is available.</p>
    </main>
  );
}
