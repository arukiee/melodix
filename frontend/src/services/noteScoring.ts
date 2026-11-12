export type NoteResultType = 'correct' | 'wrong_pitch' | 'early' | 'late' | 'missed';

export interface ExpectedNote {
  pitch: number;
  startTime: number;
  duration: number;
}

export interface PlayedNote {
  pitch: number;
  time: number;
}

export interface NoteResult {
  expectedPitch: number;
  playedPitch: number | null;
  result: NoteResultType;
  timingOffsetMs: number | null;
}

export interface NoteScore {
  notes: NoteResult[];
  extraNotes: PlayedNote[];
  accuracy: number;
}

export function scoreNotes(
  expected: ExpectedNote[],
  played: PlayedNote[],
  toleranceMs = 150,
): NoteScore {
  const available = played.map((note, index) => ({ ...note, index }));
  const notes: NoteResult[] = expected.map((target) => {
    const samePitch = available.filter((note) => note.pitch === target.pitch);
    const candidate = (samePitch.length ? samePitch : available)
      .sort((a, b) => Math.abs(a.time - target.startTime) - Math.abs(b.time - target.startTime))[0];

    if (!candidate) {
      return { expectedPitch: target.pitch, playedPitch: null, result: 'missed', timingOffsetMs: null };
    }

    available.splice(available.findIndex((note) => note.index === candidate.index), 1);
    const offsetMs = (candidate.time - target.startTime) * 1000;
    if (candidate.pitch !== target.pitch) {
      return { expectedPitch: target.pitch, playedPitch: candidate.pitch, result: 'wrong_pitch', timingOffsetMs: offsetMs };
    }
    if (Math.abs(offsetMs) <= toleranceMs) {
      return { expectedPitch: target.pitch, playedPitch: candidate.pitch, result: 'correct', timingOffsetMs: offsetMs };
    }
    return {
      expectedPitch: target.pitch,
      playedPitch: candidate.pitch,
      result: offsetMs < 0 ? 'early' : 'late',
      timingOffsetMs: offsetMs,
    };
  });

  const correct = notes.filter((note) => note.result === 'correct').length;
  return { notes, extraNotes: available, accuracy: expected.length ? correct / expected.length : 1 };
}
