"""Offline MedleyDB Melody2 check. Supply a matching mix WAV and frame CSV."""
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

import numpy as np
from mir_eval.melody import evaluate


def render(times, notes):
    # A melody has one pitch per frame. Pick the loudest active event without seeing the labels.
    result = np.zeros(len(times))
    for start, end, pitch, *_ in sorted(notes, key=lambda n: n[3]):
        a, b = np.searchsorted(times, [start, end])
        result[a:b] = 440 * 2 ** ((pitch - 69) / 12)
    return result


def report(label, times, hz, notes):
    estimate = render(times, notes)
    voiced = hz > 0
    active = estimate > 0
    scores = evaluate(times, hz, times, estimate)
    print(label, len(notes), "events, RPA / recall / false alarm",
          *(round(float(scores[k]), 4) for k in ("Raw Pitch Accuracy", "Voicing Recall", "Voicing False Alarm")))
    gaps = np.flatnonzero(np.diff(np.r_[False, ~voiced, False])).reshape(-1, 2)
    interior = [(active[a:b].sum(), a, b) for a, b in gaps
                if a and b < len(times)]
    if interior:
        count, a, b = max(interior)
        print("worst internal gap by false frames", times[a], times[b], count, "/", b-a)


if __name__ == "__main__":
    import os
    os.environ["DATABASE_URL"] = "sqlite://"
    from app.api import import_song
    from app.services.music_engine import melody_extractor as ex

    assert np.array_equal(render(np.arange(4), [(0, 2, 69, 10), (1, 3, 81, 20)]), [440, 880, 880, 0])
    mix, csv = map(Path, sys.argv[1:])
    times, hz = np.loadtxt(csv, delimiter=",", unpack=True)
    assert np.all(np.diff(times) > 0) and np.any(hz > 0) and np.any(hz == 0)
    import soundfile as sf
    assert abs(sf.info(mix).duration - times[-1]) < .05
    extract = ex.pitch_curve_to_notes

    def capture(*args, **kwargs):
        notes = extract(*args, **kwargs)
        report("raw", times, hz, [(n["onset"], n["onset"] + n["duration"], n["midi"],
                                   n["velocity"]) for n in notes])
        return notes

    with tempfile.TemporaryDirectory() as folder, patch.object(import_song, "STEM_CACHE_DIR", Path(folder)):
        with patch.object(ex, "pitch_curve_to_notes", side_effect=capture) as tracker:
            auto, _ = import_song._transcribe_melody(str(mix), mix.name)
            assert tracker.called
        print("selected", ex.select_melody_stem(ex.separate_stems(import_song._stem_cache_copy(str(mix))))[1:])
        report("preview", times, hz, auto)
        report("Basic Pitch", times, hz, import_song._transcribe_melody(str(mix), mix.name, piano=True)[0])
