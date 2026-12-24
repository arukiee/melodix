import { noteFromName, WHITE_PITCH_CLASSES } from './pianoNotes.js';
import { holdResult } from './noteScoring.js';

/** One correctly played note: when the song wanted it and when it was pressed, in seconds on the same clock. */
export interface CoachHit { expected: number; played: number }

const midiOf = (name: string) => noteFromName(name)?.midi ?? null;
const isWhite = (midi: number) => WHITE_PITCH_CLASSES.has(midi % 12);
const plural = (count: number, word: string) => `${count} ${word}${count === 1 ? '' : 's'}`;

/** Where the right key is, from the key the learner pressed. */
export function keyHint(target: string, played: string): string {
  const want = midiOf(target);
  const got = midiOf(played);
  if (want === null || got === null || want === got) return '';
  const diff = want - got;
  const side = diff > 0 ? 'right' : 'left';
  if (diff % 12 === 0) {
    const octaves = Math.abs(diff) / 12;
    return `You played ${played}. Right note, wrong octave: ${target} is ${octaves === 1 ? 'one octave' : plural(octaves, 'octave')} ${diff > 0 ? 'higher' : 'lower'}.`;
  }
  if (Math.abs(diff) === 1) return `You played ${played}. ${target} is the very next key to the ${side}.`;
  if (isWhite(want) && isWhite(got)) {
    let steps = 0;
    for (let midi = Math.min(want, got) + 1; midi <= Math.max(want, got); midi++) if (isWhite(midi)) steps++;
    return `You played ${played}. ${target} is ${plural(steps, 'white key')} to the ${side}.`;
  }
  return `You played ${played}. ${target} is ${plural(Math.abs(diff), 'key')} to the ${side}, counting black keys.`;
}

/** Too fast, too slow, early or late, from the latest correct notes. Empty when the playing is steady. */
export function paceCue(hits: CoachHit[], bpm?: number): string {
  const recent = hits.slice(-6);
  const expectedSpan = recent.length === 6 ? recent[5].expected - recent[0].expected : 0;
  if (expectedSpan >= 1.5) {
    const changes = recent.slice(1).map((hit, i) => hit.played - recent[i].played - (hit.expected - recent[i].expected));
    const ratio = (recent[5].played - recent[0].played) / expectedSpan;
    const yours = bpm ? ` (about ${Math.round(bpm / ratio)} BPM, aim for ${Math.round(bpm)})` : '';
    if (ratio > 0 && ratio < 0.85 && changes.filter(delta => delta < 0).length >= 3) return `You're going too fast${yours}. Slow down and follow the beat.`;
    if (ratio > 1.18 && changes.filter(delta => delta > 0).length >= 3) return `You're going too slow${yours}. Keep up with the beat.`;
  }
  const offsets = hits.slice(-3).map(hit => hit.played - hit.expected);
  if (offsets.length === 3 && offsets.every(offset => offset > 0.15)) return 'Your last three notes were late. Play a little sooner.';
  if (offsets.length === 3 && offsets.every(offset => offset < -0.15)) return 'Your last three notes were early. Wait for the beat.';
  return '';
}

/**
 * The live coach for one key press during a timed run. Finds the song note nearest the press, records a hit
 * when the key is right (a hit list is reset by a wrong key, so it also counts the streak) and returns the cue to show.
 */
export function coachPress(
  events: { note: string; relative_time: number }[], hits: CoachHit[], note: string, time: number, bpm?: number,
): string {
  const played = midiOf(note);
  let nearest = -1;
  events.forEach((event, index) => {
    if (nearest < 0 || Math.abs(event.relative_time - time) < Math.abs(events[nearest].relative_time - time)) nearest = index;
  });
  if (played === null || nearest < 0 || Math.abs(events[nearest].relative_time - time) > 0.6) return '';
  const at = events[nearest].relative_time;
  // A chord is several notes at one time: any of them counts.
  if (events.some(event => event.relative_time === at && midiOf(event.note) === played)) {
    hits.push({ expected: at, played: time });
    if (hits.length % 8 === 0) return `${hits.length} in a row. Nice and steady!`;
    return paceCue(hits, bpm);
  }
  hits.length = 0;
  return keyHint(events[nearest].note, note);
}

/**
 * The live coach for one key release: says so when the right note was let go too soon or held well into the next.
 * Times are song seconds, on the same clock as coachPress.
 */
export function coachRelease(
  events: { note: string; relative_time: number; duration: number }[], note: string, pressed: number, released: number, bpm?: number,
): string {
  const played = midiOf(note);
  const target = events
    .filter(event => midiOf(event.note) === played && Math.abs(event.relative_time - pressed) <= 0.6)
    .sort((a, b) => Math.abs(a.relative_time - pressed) - Math.abs(b.relative_time - pressed))[0];
  if (!target) return '';
  const result = holdResult(target.duration, released - pressed);
  const beats = bpm ? Math.round(target.duration * bpm / 60 * 4) / 4 : 0;
  const length = beats ? ` for ${beats === 1 ? '1 beat' : `${beats} beats`}` : '';
  if (result === 'short') return `Hold ${note} longer${length}: you let go too soon.`;
  if (result === 'long') return `Let go of ${note} sooner, so the next note starts cleanly.`;
  return '';
}
