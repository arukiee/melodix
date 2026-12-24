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


def test_curriculum_teaches_roots_then_chords_then_the_original_held_chords():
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
    assert left == ["C3", "E3", "G3"]


def test_hook_and_whole_melody_keep_the_count_in_beat_at_each_tempo():
    notes = [_note("E4", 64, i * 0.5) for i in range(8)]
    levels = LearningPlanGenerator.generate_curriculum(
        [{"display_label": "Intro", "start_time": 0.0, "notes": notes}], bpm=120,
    )["levels"]
    for mission in [levels[0]["missions"][0], *levels[1]["missions"][-2:]]:
        events = mission["expectedEvents"]
        assert len(events) == 8
        for index, event in enumerate(events):
            assert (event["midi"], event["beat"]) == (64, index)
            assert abs(event["relative_time"] - index * 60 / mission["bpm"]) < 1e-6
            assert abs(event["duration"] - 60 / mission["bpm"]) < 1e-6


def test_melody_only_does_not_invent_a_left_hand_to_grade():
    levels = LearningPlanGenerator.generate_curriculum(
        [{"display_label": "Intro", "start_time": 0, "notes": [_note("E4", 64, 0)]}], bpm=120,
    )["levels"]
    assert not levels[2]["missions"] and not levels[3]["missions"]
    assert [event["note"] for event in levels[4]["missions"][0]["expectedEvents"]] == ["E4"]
