"""Make a transcribed song learnable: three difficulty levels in an easy key, stored as difficulty_variants.

EASY = melody only, MEDIUM = melody + left-hand roots, HARD = melody + left-hand triads.
Notes keep their source transcription note, so practice results still link to the song.
"""

from __future__ import annotations

import numpy as np
from sqlalchemy.orm import Session

from app.models.difficulty_note import DifficultyNote
from app.models.difficulty_variant import DifficultyVariant
from app.services.music_engine.melody_processor import fit_piano_range, quantize_to_beats

# divisions per beat, right-hand notes per second (at full speed), fold leaps over an octave, left hand
LEVELS = {
    "EASY": {"divisions": 2, "max_per_second": 3, "fold_leaps": True, "left": None},
    "MEDIUM": {"divisions": 2, "max_per_second": 4, "fold_leaps": True, "left": "roots"},
    "HARD": {"divisions": 4, "max_per_second": 6, "fold_leaps": False, "left": "chords"},
}
_EASY_MAJOR = (0, 7, 5)  # C, G, F
_EASY_MINOR = (9, 4, 2)  # A, E, D minor
_MAJOR = [6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88]  # Krumhansl-Kessler, as key_detector
_MINOR = [6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17]


def easy_key_shift(pitches_and_lengths: list[tuple[int, float]]) -> int:
    """Semitones (-6..+5) that move the detected key to the nearest of C/G/F major or A/E/D minor."""
    weights = np.zeros(12)
    for pitch, length in pitches_and_lengths:
        weights[pitch % 12] += length
    if weights.std() == 0:
        return 0
    _, root, minor = max((float(np.corrcoef(np.roll(weights, -root), profile)[0, 1]), root, minor)
                         for root in range(12) for profile, minor in ((_MAJOR, False), (_MINOR, True)))
    shifts = [((target - root + 6) % 12) - 6 for target in (_EASY_MINOR if minor else _EASY_MAJOR)]
    return min(shifts, key=lambda shift: (abs(shift), shift))


def _thin(right: list[dict], max_per_second: float, beat: float) -> list[dict]:
    """Drop the least important notes until no 1-second window holds more than the limit."""
    def importance(note):
        on_beat = abs(note["start_time"] / beat - round(note["start_time"] / beat)) < 0.05
        return (note["end_time"] - note["start_time"]) + (0.5 if on_beat else 0.0)

    kept = list(right)
    changed = True
    while changed:
        changed = False
        for note in kept:
            window = [other for other in kept if note["start_time"] <= other["start_time"] < note["start_time"] + 1.0]
            if len(window) > max_per_second:
                kept.remove(min(window, key=importance))
                changed = True
                break
    return kept


def make_learnable(notes, level: str, bpm: float, shift: int) -> list[dict]:
    """notes: TranscriptionNote rows (melody at C4 and up, left-hand chord tones below)."""
    rules = LEVELS[level]
    beat = 60.0 / float(bpm or 120)
    right = sorted((n for n in notes if n.midi_number >= 60), key=lambda n: (n.start_time, n.sequence_index))
    left = [n for n in notes if n.midi_number < 60]
    if not right:
        return []
    last_end = max(n.end_time for n in notes)
    beats = np.arange(0.0, last_end + 2 * beat, beat)
    # The fifth field carries the note's index through the shared helpers, which do not read it.
    events = [(n.start_time, n.end_time, n.midi_number + shift, 80, index) for index, n in enumerate(right)]
    events = fit_piano_range(quantize_to_beats(events, beats, rules["divisions"]))
    melody = []
    for start, end, pitch, _, index in events:
        if rules["fold_leaps"] and melody:
            previous = melody[-1]["midi_number"]
            while pitch - previous > 12 and pitch - 12 >= 60:
                pitch -= 12
            while previous - pitch > 12 and pitch + 12 <= 84:
                pitch += 12
        melody.append({"source": right[int(index)], "midi_number": pitch, "start_time": start, "end_time": end,
                       "hand": "RIGHT"})
    melody = _thin(melody, rules["max_per_second"], beat)
    # Thinning leaves gaps where notes were dropped: the kept note holds until the next one, as a pianist plays it.
    for note, following in zip(melody, melody[1:]):
        if 0.0 <= following["start_time"] - note["end_time"] <= beat:
            note["end_time"] = following["start_time"]

    accompaniment = []
    chords: dict[float, list] = {}
    for n in left:
        chords.setdefault(n.start_time, []).append(n)
    for start, chord in sorted(chords.items()):
        chord.sort(key=lambda n: n.midi_number)
        chosen = chord[:1] if rules["left"] == "roots" else chord if rules["left"] == "chords" else []
        # Keep the whole chord in F2-B3 by moving it in octaves together.
        octave = 0
        while chord[0].midi_number + shift + octave < 41:
            octave += 12
        while chord[-1].midi_number + shift + octave > 59 and chord[0].midi_number + shift + octave - 12 >= 41:
            octave -= 12
        accompaniment += [{"source": n, "midi_number": n.midi_number + shift + octave, "start_time": n.start_time,
                           "end_time": n.end_time, "hand": "LEFT"} for n in chosen]
    return sorted(melody + accompaniment, key=lambda note: (note["start_time"], note["midi_number"]))


def store_learnable_levels(db: Session, transcription, bpm) -> dict[str, DifficultyVariant]:
    """Write (or rewrite) EASY, MEDIUM and HARD variants for a transcription. Caller commits."""
    from app.services.music_engine.transcription_service import midi_to_note_name

    notes = list(transcription.notes)
    shift = easy_key_shift([(n.midi_number, n.end_time - n.start_time) for n in notes])
    beat = 60.0 / float(bpm or 120)
    variants = {}
    for level in LEVELS:
        old = db.query(DifficultyVariant).filter_by(transcription_id=transcription.id, level=level).first()
        if old:
            db.query(DifficultyNote).filter_by(difficulty_variant_id=old.id).delete()
            db.delete(old)
            db.flush()
        chosen = make_learnable(notes, level, bpm, shift)
        variant = DifficultyVariant(
            transcription_id=transcription.id, song_id=transcription.song_id,
            processing_job_id=transcription.processing_job_id, level=level, note_count=len(chosen),
            hands_used="RH" if LEVELS[level]["left"] is None else "BOTH", engine_version="learnable-1",
            metrics={"key_shift": shift, **LEVELS[level]},
        )
        db.add(variant)
        db.flush()
        for index, note in enumerate(chosen):
            beats = note["start_time"] / beat
            db.add(DifficultyNote(
                difficulty_variant_id=variant.id, source_note_id=note["source"].id, sequence_index=index,
                midi_number=note["midi_number"], note_name=midi_to_note_name(note["midi_number"]),
                start_time=note["start_time"], end_time=note["end_time"],
                duration=round(note["end_time"] - note["start_time"], 6), hand=note["hand"],
                measure_number=int(beats // 4) + 1, beat_position=round(beats % 4 + 1, 3),
            ))
        variants[level] = variant
    return variants
