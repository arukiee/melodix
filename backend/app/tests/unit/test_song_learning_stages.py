import types

import numpy as np

from app.services.music_engine.chord_detector import chords_from_audio, left_hand_chords
from app.services.music_engine.curriculum import LearningPlanGenerator


def _triad(midis, seconds, sr=22050):
    t = np.arange(int(seconds * sr)) / sr
    return sum(np.sin(2 * np.pi * 440 * 2 ** ((m - 69) / 12) * t) for m in midis) / 3


def test_chords_from_audio_names_major_and_minor_triads():
    sr = 22050
    y = np.concatenate([_triad([48, 52, 55], 2.0), _triad([45, 48, 52], 2.0)])  # C major, A minor
    beats = np.arange(0, 4.0, 0.5)

    chords = chords_from_audio(y, sr, beats, beats_per_chord=2)

    assert [(round(start, 2), root, minor) for start, _, root, minor in chords] == [(0.0, 0, False), (2.0, 9, True)]


def test_left_hand_chords_stay_below_middle_c():
    notes = left_hand_chords([(0.0, 2.0, 0, False), (2.0, 4.0, 9, True), (4.0, 6.0, 4, False)])

    assert [n[2] for n in notes] == [48, 52, 55, 45, 48, 52, 52, 56, 59]
    assert max(n[2] for n in notes) < 60


def _note(name, midi, start, duration=0.5, hand="RIGHT"):
    return types.SimpleNamespace(note_name=name, midi_number=midi, start_time=start, end_time=start + duration,
                                 duration=duration, hand=hand, measure_number=None)


def test_curriculum_teaches_roots_then_chords_then_a_moving_left_hand():
    melody = [_note(n, m, i * 0.5) for i, (n, m) in enumerate([("E4", 64), ("D4", 62), ("C4", 60), ("D4", 62)])]
    chords = [_note(n, m, 0.0, 2.0, "LEFT") for n, m in [("C3", 48), ("E3", 52), ("G3", 55)]]
    sections = [{"display_label": "Chorus", "start_time": 0.0, "notes": melody + chords}]

    levels = LearningPlanGenerator.generate_curriculum(sections, bpm=120.0)["levels"]
    titles = [[m["title"] for m in level["missions"]] for level in levels]

    assert titles[0] == ["Meet the Song — the Hook", "Melody: One Note at a Time — Chorus"]
    assert titles[1][-2:] == ["Whole Melody — 80% speed", "Whole Melody — full speed"]
    assert titles[2] == ["Left Hand Roots — Chorus", "Left Hand Chords — Chorus"]
    assert titles[3] == ["Melody + Roots — Chorus", "Melody + Chords — Chorus"]
    assert [e["note"] for e in levels[2]["missions"][0]["expectedEvents"]] == ["C3"]
    left = [e["note"] for e in levels[4]["missions"][0]["expectedEvents"] if e["hand"] == "left"]
    assert left == ["C3", "G3", "E3", "G3"]
