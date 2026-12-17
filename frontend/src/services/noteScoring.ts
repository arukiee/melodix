export type NoteResultType = 'correct' | 'wrong_pitch' | 'early' | 'late' | 'missed';

export interface ExpectedNote {
  pitch: number;
  startTime: number;
  duration: number;
}

export interface PlayedNote {
  pitch: number;
  time: number;
  /** Seconds the key was held, when the release was seen. */
  duration?: number;
}

export type HoldResult = 'ok' | 'short' | 'long';

export interface NoteResult {
  expectedPitch: number;
  playedPitch: number | null;
  result: NoteResultType;
  timingOffsetMs: number | null;
  /** How long the right key was held against the note's length; null when not judged. */
  hold: HoldResult | null;
}

export interface NoteScore {
  notes: NoteResult[];
  extraNotes: PlayedNote[];
  /** Correct pitch and on time, out of all expected notes (drives XP and stars). */
  accuracy: number;
  /** Right key pressed, whatever the timing. */
  pitchAccuracy: number;
  /** Of the right keys, how many landed inside the timing window. */
  timingAccuracy: number;
  /** Tempo-independent: do the gaps between notes keep the song's proportions? */
  rhythmAccuracy: number;
  /** Of the right keys whose release was seen, how many were held for about the note's length. */
  holdAccuracy: number | null;
}

/** Notes shorter than this are not judged on release: a quick tap is fine. */
export const MIN_JUDGED_HOLD_S = 0.3;

/** Short below 60% of the note; long once it runs half the note (plus a little) into the next one. */
export function holdResult(expectedDuration: number, heldDuration: number | undefined): HoldResult | null {
  if (heldDuration === undefined || !(expectedDuration >= MIN_JUDGED_HOLD_S)) return null;
  if (heldDuration < expectedDuration * 0.6) return 'short';
  if (heldDuration > expectedDuration * 1.5 + 0.25) return 'long';
  return 'ok';
}

const GAP_COST = 0.75; // a miss plus an extra (1.5) costs more than one wrong key (1)
const CHORD_WINDOW_S = 0.05;

// Weighted edit distance on pitch. Timing is scored after traceback.
function alignNotes(expected: ExpectedNote[], played: PlayedNote[]): Array<[number | null, number | null]> {
  const rows = expected.length;
  const cols = played.length;
  const cost = Array.from({ length: rows + 1 }, (_, i) => Array.from({ length: cols + 1 }, (_, j) => (i + j) * GAP_COST));
  for (let i = 1; i <= rows; i += 1) {
    for (let j = 1; j <= cols; j += 1) {
      const pitchCost = expected[i - 1].pitch === played[j - 1].pitch ? 0 : 1;
      cost[i][j] = Math.min(cost[i - 1][j - 1] + pitchCost, cost[i - 1][j] + GAP_COST, cost[i][j - 1] + GAP_COST);
    }
  }
  const path: Array<[number | null, number | null]> = [];
  let i = rows;
  let j = cols;
  while (i > 0 || j > 0) {
    if (i > 0 && j > 0) {
      const pitchCost = expected[i - 1].pitch === played[j - 1].pitch ? 0 : 1;
      // Resolve indistinguishable repeated pitches without charging timing as an edit.
      if (i > 1 && !pitchCost && expected[i - 2].pitch === expected[i - 1].pitch &&
          cost[i][j] === cost[i - 1][j] + GAP_COST &&
          played[j - 1].time < (expected[i - 2].startTime + expected[i - 1].startTime) / 2) {
        path.push([--i, null]);
        continue;
      }
      if (Math.abs(cost[i][j] - (cost[i - 1][j - 1] + pitchCost)) < 1e-9) {
        path.push([i - 1, j - 1]); i -= 1; j -= 1; continue;
      }
    }
    if (i > 0 && (j === 0 || Math.abs(cost[i][j] - (cost[i - 1][j] + GAP_COST)) < 1e-9)) {
      path.push([i - 1, null]); i -= 1;
    } else {
      path.push([null, j - 1]); j -= 1;
    }
  }
  return path.reverse();
}

/** Share of note-to-note gaps within 25% of the expected gap, after scaling to the player's own tempo. */
function rhythmAccuracy(pairs: Array<[ExpectedNote, PlayedNote]>): number {
  const gaps = pairs.slice(1)
    .map(([target, note], k) => [target.startTime - pairs[k][0].startTime, note.time - pairs[k][1].time])
    .filter(([expectedGap]) => expectedGap > CHORD_WINDOW_S);
  if (!gaps.length) return pairs.length ? 1 : 0;
  const ratios = gaps.map(([expectedGap, playedGap]) => playedGap / expectedGap).sort((a, b) => a - b);
  const tempo = ratios[Math.floor(ratios.length / 2)];
  if (!(tempo > 0)) return 0;
  return gaps.filter(([expectedGap, playedGap]) => Math.abs(playedGap / (expectedGap * tempo) - 1) <= 0.25).length / gaps.length;
}

export function scoreNotes(
  expected: ExpectedNote[],
  played: PlayedNote[],
  toleranceMs = 150,
): NoteScore {
  // Order chord tones by pitch so simultaneous notes line up whichever key went down first.
  const order = expected.map((_, index) => index)
    .sort((a, b) => expected[a].startTime - expected[b].startTime || expected[a].pitch - expected[b].pitch);
  const sortedExpected = order.map(index => expected[index]);
  const sortedPlayed = [...played];
  for (let i = 0; i < sortedExpected.length; ) {
    const onset = sortedExpected[i].startTime;
    const start = i++;
    while (i < sortedExpected.length && sortedExpected[i].startTime === onset) i++;
    if (i - start < 2) continue;
    const slots = played.flatMap((note, j) => Math.abs(note.time - onset) <= toleranceMs / 1000 ? [j] : []);
    if (slots.length < 2 || played[slots[slots.length - 1]].time - played[slots[0]].time > toleranceMs / 1000) continue;
    const tones = slots.map(j => played[j]).sort((a, b) => a.pitch - b.pitch);
    slots.forEach((j, k) => { sortedPlayed[j] = tones[k]; });
  }

  const notes: NoteResult[] = new Array(expected.length);
  const extraNotes: PlayedNote[] = [];
  const pitchPairs: Array<[ExpectedNote, PlayedNote]> = [];
  for (const [e, p] of alignNotes(sortedExpected, sortedPlayed)) {
    if (e === null) { extraNotes.push(sortedPlayed[p!]); continue; }
    const target = sortedExpected[e];
    const slot = order[e];
    if (p === null) {
      notes[slot] = { expectedPitch: target.pitch, playedPitch: null, result: 'missed', timingOffsetMs: null, hold: null };
      continue;
    }
    const candidate = sortedPlayed[p];
    const offsetMs = (candidate.time - target.startTime) * 1000;
    let result: NoteResultType;
    if (candidate.pitch !== target.pitch) result = 'wrong_pitch';
    else {
      pitchPairs.push([target, candidate]);
      result = Math.abs(offsetMs) <= toleranceMs ? 'correct' : offsetMs < 0 ? 'early' : 'late';
    }
    const hold = candidate.pitch === target.pitch ? holdResult(target.duration, candidate.duration) : null;
    notes[slot] = { expectedPitch: target.pitch, playedPitch: candidate.pitch, result, timingOffsetMs: offsetMs, hold };
  }

  const correct = notes.filter((note) => note.result === 'correct').length;
  const holds = notes.filter(note => note.hold !== null);
  return {
    notes,
    extraNotes,
    accuracy: expected.length ? correct / expected.length : 1,
    pitchAccuracy: expected.length ? pitchPairs.length / expected.length : 1,
    timingAccuracy: pitchPairs.length ? correct / pitchPairs.length : 0,
    rhythmAccuracy: rhythmAccuracy(pitchPairs),
    holdAccuracy: holds.length ? holds.filter(note => note.hold === 'ok').length / holds.length : null,
  };
}
