export type Verdict = 'got_it' | 'almost' | 'try_again';

export const VERDICT_TEXT: Record<Verdict, string> = { got_it: 'Got it', almost: 'Almost', try_again: 'Try again' };

/** A pattern's credit (0 to 1) decides over its right/wrong flag. */
export function verdictFor(correct: boolean, credit?: number | null): Verdict {
  if (credit !== undefined && credit !== null) return credit >= 1 ? 'got_it' : credit > 0 ? 'almost' : 'try_again';
  return correct ? 'got_it' : 'try_again';
}

/** Same rule as the server, for untimed retries that are not saved. */
export function localVerdict(played: string[], target: string[]): Verdict {
  const hits = target.filter((note, index) => played[index] === note).length;
  return verdictFor(hits === target.length, target.length > 1 ? hits / target.length : null);
}

/** Learners see letter names only: "Meet middle C (C4)" -> "Meet middle C", "C4" -> "C". */
export const letters = (text: string) => text.replace(/ \(([A-G])4\)/g, '').replace(/\b([A-G])4\b/g, '$1');

/** Same window as the server's PILOT_ONSET_WINDOW_MS. */
export const ONSET_WINDOW_MS = 250;

/** Falling-note card: a note counts when it is the right key within the window of the line. */
export function timedVerdict(played: string[], errorsMs: number[], target: string[]): Verdict {
  return localVerdict(played.map((note, index) => Math.abs(errorsMs[index] ?? Infinity) <= ONSET_WINDOW_MS ? note : '-'), target);
}

export function onsetWord(errorMs: number | undefined): string {
  if (errorMs === undefined) return 'Missed';
  return Math.abs(errorMs) <= ONSET_WINDOW_MS ? 'On time' : errorMs < 0 ? 'Early' : 'Late';
}
