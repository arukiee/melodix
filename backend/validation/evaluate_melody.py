"""Score the song -> piano pipeline on your own songs.

Usage (from backend/):  python -m validation.evaluate_melody path/to/song.mp3 [more songs...]

For each song it prints playability numbers. If a MIDI file with the same name sits next to
the audio (song.mid holding just the tune), it also prints how close the melody is to it:
- tune match: how alike the two note sequences are, ignoring timing and octave (works with any MIDI)
- note F1: notes that start within 50 ms on the same pitch class (only meaningful if the MIDI is
  lined up with the recording)
"""

from __future__ import annotations

import sys
from pathlib import Path


def _sequence_match(ours: list[int], reference: list[int]) -> float:
    """1 - edit distance / length over pitch classes, so octave moves and timing do not count."""
    previous = list(range(len(reference) + 1))
    for i, a in enumerate(ours, 1):
        current = [i]
        for j, b in enumerate(reference, 1):
            current.append(min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + (a % 12 != b % 12)))
        previous = current
    return 1 - previous[-1] / max(len(ours), len(reference), 1)


def _note_f1(ours: list[tuple[float, int]], reference: list[tuple[float, int]], tolerance: float = 0.05) -> float:
    unmatched = list(reference)
    hits = 0
    for start, pitch in ours:
        match = next((r for r in unmatched if abs(r[0] - start) <= tolerance and r[1] % 12 == pitch % 12), None)
        if match:
            unmatched.remove(match)
            hits += 1
    if not ours or not reference:
        return 0.0
    precision, recall = hits / len(ours), hits / len(reference)
    return 0.0 if hits == 0 else 2 * precision * recall / (precision + recall)


def evaluate(audio_path: Path) -> dict:
    from app.api.import_song import _transcribe_melody

    notes, bpm = _transcribe_melody(str(audio_path), audio_path.name)
    melody = [n for n in notes if n[2] >= 60]
    chords = {round(n[0], 3) for n in notes if n[2] < 60}
    length = max((n[1] for n in notes), default=0.0) or 1.0
    result = {
        "song": audio_path.name,
        "bpm": bpm,
        "melody notes": len(melody),
        "left-hand chords": len(chords),
        "melody notes per second": round(len(melody) / length, 2),
        "largest melody leap (semitones)": max((abs(b[2] - a[2]) for a, b in zip(melody, melody[1:])), default=0),
        "melody notes shorter than an 8th note": sum((n[1] - n[0]) < 60.0 / bpm / 2 - 1e-6 for n in melody),
    }
    reference_path = audio_path.with_suffix(".mid")
    if reference_path.exists():
        import pretty_midi

        reference = sorted((n.start, n.pitch) for inst in pretty_midi.PrettyMIDI(str(reference_path)).instruments
                           if not inst.is_drum for n in inst.notes)
        result["tune match (0-1)"] = round(_sequence_match([n[2] for n in melody], [p for _, p in reference]), 3)
        result["note F1, if MIDI is aligned (0-1)"] = round(_note_f1([(n[0], n[2]) for n in melody], reference), 3)
    return result


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    for path in sys.argv[1:]:
        print()
        for key, value in evaluate(Path(path)).items():
            print(f"{key:>40}: {value}")
