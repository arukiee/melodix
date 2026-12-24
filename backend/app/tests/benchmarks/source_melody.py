"""Local only. Compare source tracks, intact Basic Pitch events and annotated solo voices."""
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import numpy as np
from mir_eval.transcription import match_notes

from mixed_frames import report

os.environ["DATABASE_URL"] = "sqlite://"
from app.api.import_song import _transcribe_melody
from app.services.music_engine.melody_extractor import pitch_curve_to_notes, track_melody


def single_line(notes):
    # Offline control. Keep complete attacks by descending velocity, with earlier onset breaking ties.
    kept = []
    for note in sorted(notes, key=lambda n: (-n[3], n[0])):
        if all(note[1] <= a or note[0] >= b for a, b, *_ in kept):
            kept.append(note)
    return sorted(kept)


def vocal(path):
    curve = track_melody(path, device="cpu")
    notes = pitch_curve_to_notes(curve, max_gap=.03, max_semitone_diff=0)
    return [(n["onset"], n["onset"] + n["duration"], n["midi"], n["velocity"]) for n in notes]


def note_counts(notes, reference):
    start, pitch, duration = reference.T
    estimates = np.array([n[:3] for n in notes]).reshape(-1, 3)
    freq = 440 * 2 ** ((estimates[:, 2] - 69) / 12)
    intervals = np.column_stack((start, start + duration))
    return [len(match_notes(intervals, pitch, estimates[:, :2], freq, offset_ratio=r)) for r in (None, .2)]


def solo(archive):
    with ZipFile(archive) as z, TemporaryDirectory() as tmp:
        for i in (1, 2, 3):
            name = f"vocadito_{i}"
            path = Path(tmp) / (name + ".wav")
            path.write_bytes(z.read("zenodo_data/Audio/" + path.name))

            def annotation(member):
                with z.open("zenodo_data/Annotations/" + member) as f:
                    return np.loadtxt(f, delimiter=",")

            t, hz = annotation(f"F0/{name}_f0.csv").T
            basic, _ = _transcribe_melody(str(path), path.name, piano=True)
            for label, notes in [("Basic", basic), ("line", single_line(basic)), ("vocal", vocal(path))]:
                report(name + " " + label, t, hz, notes)
                for annotator in ("A1", "A2"):
                    ref = annotation(f"Notes/{name}_notes{annotator}.csv")
                    print(name, label, annotator, "reference, estimated, attacks, releases",
                          len(ref), len(notes), *note_counts(notes, ref), flush=True)


if __name__ == "__main__":
    a, b = (0, .3, 57, 80), (.3, .5, 57, 90)
    assert single_line([a, b, (0, .5, 36, 40), (1, 2, 72, 50)]) == [a, b, (1, 2, 72, 50)]
    assert note_counts([a], np.array([[0, 220, .3]])) == [1, 1]
    if len(sys.argv) == 2:
        solo(sys.argv[1])
    else:
        csv, mix, *stems = map(Path, sys.argv[1:])
        times, hz = np.loadtxt(csv, delimiter=",", unpack=True)
        basic, _ = _transcribe_melody(str(mix), mix.name, piano=True)
        report("Basic", times, hz, basic)
        report("line", times, hz, single_line(basic))
        if stems:
            for path in (mix, *stems):
                report(path.name, times, hz, vocal(path))
