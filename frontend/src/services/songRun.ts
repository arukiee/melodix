import { scoreNotes, type PlayedNote } from './noteScoring.js';
import { scoreSong, type SongNoteResult, type SongScore } from './songScoring.js';

export interface RunNote { midi: number; start_ms: number; duration_ms: number }
export type NoteOutcome = 'pending' | 'correct' | 'early' | 'late' | 'wrong' | 'missed';

export interface SongRun {
  notes: RunNote[];
  presses: PlayedNote[];
  results: Array<SongNoteResult | undefined>;
  outcomes: NoteOutcome[];
  pointer: number;
  done: boolean;
  /** First wrong key pressed for each note, for coach feedback. */
  played: Array<number | undefined>;
}

export interface RunSummary { missed: number; early: number; late: number; wrong_pairs: Array<[number, number]> }

export const TIMING_HIT_MS = 100;

// Array.from fills every slot; Array(n) leaves holes that .some/.every skip, which ended songs after one note.
export function createRun(notes: RunNote[]): SongRun {
  return {
    notes, presses: [],
    results: Array.from({ length: notes.length }, () => undefined),
    outcomes: Array.from({ length: notes.length }, (): NoteOutcome => 'pending'),
    pointer: 0,
    done: notes.length === 0,
    played: Array.from({ length: notes.length }, () => undefined),
  };
}

function record(run: SongRun, index: number, result: SongNoteResult, outcome: NoteOutcome) {
  if (run.results[index] !== undefined) return;
  run.results[index] = result;
  run.outcomes[index] = outcome;
  run.done = run.results.every(value => value !== undefined);
}

/** Marks every unplayed note whose window closed before `nowMs` as missed. */
export function expireNotes(run: SongRun, nowMs: number, toleranceMs: number) {
  while (run.pointer < run.notes.length && nowMs > run.notes[run.pointer].start_ms + toleranceMs) {
    record(run, run.pointer, { pitch_match: false, timing_match: false, missed: true }, 'missed');
    run.pointer += 1;
  }
}

/** Timed mode: judges a key press against the current note. Presses outside the window are ignored, so repeats can't inflate the score. */
export function playTimed(run: SongRun, midi: number, nowMs: number, toleranceMs: number): { index: number; outcome: NoteOutcome } | { index: -1; outcome: 'early' } | null {
  if (nowMs >= -toleranceMs) run.presses.push({ pitch: midi, time: nowMs / 1000 });
  if (run.done) return null;
  expireNotes(run, nowMs, toleranceMs);
  const index = run.pointer;
  const target = run.notes[index];
  if (!target) return null;
  const offset = nowMs - target.start_ms;
  if (offset < -toleranceMs) return { index: -1, outcome: 'early' };
  const pitch = midi === target.midi;
  const onTime = Math.abs(offset) <= TIMING_HIT_MS;
  const outcome: NoteOutcome = !pitch ? 'wrong' : onTime ? 'correct' : offset < 0 ? 'early' : 'late';
  if (!pitch) run.played[index] = midi;
  record(run, index, { pitch_match: pitch, timing_match: onTime }, outcome);
  run.pointer += 1;
  return { index, outcome };
}

/** Wait mode: the song waits on the current note; a wrong key is counted once against it but does not advance. */
export function playWaiting(run: SongRun, midi: number): { index: number; outcome: NoteOutcome } | null {
  if (run.done) return null;
  const index = run.pointer;
  const target = run.notes[index];
  if (!target) return null;
  if (midi !== target.midi) {
    if (run.outcomes[index] === 'pending') { run.outcomes[index] = 'wrong'; run.played[index] = midi; }
    return { index, outcome: 'wrong' };
  }
  const firstTry = run.outcomes[index] === 'pending';
  record(run, index, { pitch_match: firstTry, timing_match: firstTry }, firstTry ? 'correct' : 'wrong');
  run.pointer += 1;
  return { index, outcome: firstTry ? 'correct' : 'wrong' };
}

// Live hints follow the cursor. Only the alignment of the complete take determines the timed grade.
export function finishTimed(run: SongRun, toleranceMs: number) {
  const result = scoreNotes(run.notes.map(n => ({
    pitch: n.midi, startTime: n.start_ms / 1000, duration: n.duration_ms / 1000,
  })), run.presses, toleranceMs);
  result.notes.forEach((note, index) => {
    const missed = note.result === 'missed';
    const wrong = note.result === 'wrong_pitch';
    run.outcomes[index] = note.result === 'wrong_pitch' ? 'wrong' : note.result;
    run.played[index] = wrong ? note.playedPitch ?? undefined : undefined;
    run.results[index] = {
      pitch_match: !wrong && !missed,
      timing_match: note.timingOffsetMs !== null && Math.abs(note.timingOffsetMs) <= toleranceMs,
      missed,
    };
  });
  run.done = true;
  return result.extraNotes.length;
}

export function runScore(run: SongRun): SongScore {
  return scoreSong(run.results.map(result => result ?? { pitch_match: false, timing_match: false, missed: true }));
}

/** One result per note, in order, for the server's mastery model; unplayed notes count as missed. */
export function noteResults(run: SongRun): Array<{ outcome: Exclude<NoteOutcome, 'pending'>; played?: number }> {
  return run.outcomes.map((outcome, index) => outcome === 'pending' ? { outcome: 'missed' }
    : outcome === 'wrong' && run.played[index] !== undefined ? { outcome, played: run.played[index] } : { outcome });
}

/** Facts for the coach: counts and the first few wrong notes as [target, played] MIDI pairs. */
export function runSummary(run: SongRun): RunSummary {
  const count = (outcome: NoteOutcome) => run.outcomes.filter(value => value === outcome).length;
  const wrong_pairs = run.notes.flatMap((note, index): Array<[number, number]> =>
    run.played[index] === undefined ? [] : [[note.midi, run.played[index]!]]).slice(0, 10);
  return { missed: count('missed') + count('pending'), early: count('early'), late: count('late'), wrong_pairs };
}
