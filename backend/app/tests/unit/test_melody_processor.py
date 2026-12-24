import numpy as np

from app.services.music_engine.melody_processor import (
    clean_melody_events, fit_piano_range, melody_payload, quantize_to_beats, snap_to_key, splits_beats_in_three, hold_until_next_note,
    split_at_loudness_dips,
)


def test_cleanup_keeps_highest_confidence_note_and_quantizes(monkeypatch, tmp_path):
    audio_path = tmp_path / "stem.wav"
    audio_path.write_bytes(b"placeholder")
    monkeypatch.setattr("librosa.load", lambda *args, **kwargs: (np.zeros(22050), 22050))
    monkeypatch.setattr("librosa.feature.tempo", lambda *args, **kwargs: np.array([120.0]))
    monkeypatch.setattr(
        "app.services.music_engine.melody_processor._pyin_pitch",
        lambda *args, **kwargs: None,
    )

    events = clean_melody_events([
        (0.01, 0.49, 60, 80, 0.7),
        (0.01, 0.49, 64, 100, 0.9),
        (0.51, 0.99, 62, 90, 0.8),
    ], str(audio_path))

    assert [(event[0], event[1], event[2]) for event in events] == [
        (0.0, 0.5, 64),
        (0.5, 1.0, 62),
    ]
    assert melody_payload(events) == [
        {"note": "E4", "midiNumber": 64, "startTime": 0.0, "duration": 0.5},
        {"note": "D4", "midiNumber": 62, "startTime": 0.5, "duration": 0.5},
    ]


def test_cleanup_prefers_coherent_melody_over_isolated_high_accompaniment(monkeypatch, tmp_path):
    audio_path = tmp_path / "stem.wav"
    audio_path.write_bytes(b"placeholder")
    monkeypatch.setattr("librosa.load", lambda *args, **kwargs: (np.zeros(22050), 22050))
    monkeypatch.setattr("librosa.feature.tempo", lambda *args, **kwargs: np.array([120.0]))
    monkeypatch.setattr(
        "app.services.music_engine.melody_processor._pyin_pitch",
        lambda *args, **kwargs: None,
    )

    events = clean_melody_events([
        (0.0, 0.5, 64, 90, 0.85),
        (0.0, 0.5, 84, 90, 0.95),  # brief high harmonic/accompaniment candidate
        (0.5, 1.0, 65, 90, 0.85),
        (1.0, 1.5, 67, 90, 0.85),
    ], str(audio_path))

    assert [event[2] for event in events] == [64, 65, 67]


def test_cleanup_keeps_repeated_notes_and_drops_ghosts_and_held_chord_tones(monkeypatch, tmp_path):
    audio_path = tmp_path / "stem.wav"
    audio_path.write_bytes(b"placeholder")
    monkeypatch.setattr("librosa.load", lambda *args, **kwargs: (np.zeros(22050), 22050))
    monkeypatch.setattr("librosa.feature.tempo", lambda *args, **kwargs: np.array([120.0]))
    monkeypatch.setattr("librosa.onset.onset_detect", lambda *args, **kwargs: np.array([0.0, 0.5, 1.0]))
    monkeypatch.setattr(
        "app.services.music_engine.melody_processor._pyin_pitch",
        lambda *args, **kwargs: None,
    )

    events = clean_melody_events([
        (0.0, 0.5, 64, 90, 0.7),
        (0.0, 0.08, 76, 90, 0.4),   # octave ghost on the attack
        (0.0, 2.0, 48, 60, 0.6),    # left-hand chord tone held under the melody
        (0.5, 1.0, 64, 90, 0.7),    # repeated E4, new attack
        (1.0, 1.5, 62, 90, 0.7),
    ], str(audio_path))

    assert [event[2] for event in events] == [64, 64, 62]


def test_cleanup_joins_same_pitch_fragments_without_an_attack(monkeypatch, tmp_path):
    audio_path = tmp_path / "stem.wav"
    audio_path.write_bytes(b"placeholder")
    monkeypatch.setattr("librosa.load", lambda *args, **kwargs: (np.zeros(22050), 22050))
    monkeypatch.setattr("librosa.feature.tempo", lambda *args, **kwargs: np.array([120.0]))
    monkeypatch.setattr("librosa.onset.onset_detect", lambda *args, **kwargs: np.array([0.0, 1.0]))
    monkeypatch.setattr(
        "app.services.music_engine.melody_processor._pyin_pitch",
        lambda *args, **kwargs: None,
    )

    events = clean_melody_events([
        (0.0, 0.3, 60, 90, 0.7),
        (0.3, 1.0, 60, 90, 0.7),  # sung note split by the model, no new attack
        (1.0, 1.5, 67, 90, 0.7),
    ], str(audio_path))

    assert [(event[0], event[1], event[2]) for event in events] == [(0.0, 1.0, 60), (1.0, 1.5, 67)]


def test_fit_piano_range_drops_bass_leak_and_lifts_low_vocal_line():
    events = fit_piano_range([
        (0.0, 0.5, 55, 90, 0.8),   # G3 sung melody
        (0.5, 1.0, 57, 90, 0.8),
        (1.0, 1.5, 36, 90, 0.8),   # C2 bass leaking into a gap
        (1.5, 2.0, 59, 90, 0.8),
    ])

    assert [event[2] for event in events] == [67, 69, 71]


def test_quantize_to_beats_follows_a_drifting_tempo():
    beats = [0.0, 0.5, 1.1, 1.8]  # slowing down
    events = quantize_to_beats([
        (0.02, 0.48, 60, 90, 0.8),
        (0.53, 1.12, 62, 90, 0.8),
        (1.13, 1.40, 64, 90, 0.8),  # half of the third beat
    ], beats)

    assert [(event[0], event[1], event[2]) for event in events] == [
        (0.0, 0.5, 60), (0.5, 1.1, 62), (1.1, 1.45, 64),
    ]


def test_snap_to_key_fixes_short_slips_and_keeps_long_chromatic_notes():
    c_major = [(i * 0.5, i * 0.5 + 0.5, p, 90, 0.8) for i, p in enumerate([60, 62, 64, 65, 67, 69, 71, 72, 67, 64, 60])]
    events = snap_to_key(c_major + [(6.0, 6.1, 66, 90, 0.8), (6.1, 7.0, 68, 90, 0.8)])

    assert [event[2] for event in events[-2:]] == [65, 68]


def test_split_at_loudness_dips_separates_a_repeated_syllable_but_not_vibrato():
    times = np.arange(0, 1.0, 0.01)
    loudness = np.where(np.abs(times - 0.5) < 0.03, 0.05, 1.0) + 0.1 * np.sin(2 * np.pi * 5.5 * times)
    events = split_at_loudness_dips([(0.0, 1.0, 67, 90, 0.8)], loudness, times)

    assert [(event[0], round(event[1], 2), event[2]) for event in events] == [(0.0, 0.5, 67), (0.5, 1.0, 67)]


def test_a_triplet_melody_is_detected_and_a_straight_one_is_not():
    rng = np.random.default_rng(0)
    triplets = np.cumsum(rng.choice([1 / 3, 2 / 3, 1.0], 40)) + rng.normal(0, 0.02, 40)
    straight = np.cumsum(rng.choice([0.25, 0.5, 0.75, 1.0], 40)) + rng.normal(0, 0.02, 40)
    assert splits_beats_in_three(triplets, 1.0)
    assert not splits_beats_in_three(straight, 1.0)


def test_a_triplet_melody_snaps_to_thirds_of_the_beat():
    beats = np.arange(0.0, 13.0, 1.0)
    events = [(i / 3 + 0.03, i / 3 + 0.3, 60 + i % 5, 90, 0.8) for i in range(30)]
    assert [round(event[0], 3) for event in quantize_to_beats(events, beats)[:4]] == [0.0, 0.333, 0.667, 1.0]


def test_a_note_starting_inside_a_longer_note_keeps_both():
    events = quantize_to_beats([(0.0, 1.0, 60, 90, 0.8), (0.30, 0.45, 62, 90, 0.8)], [0.0, 1.0, 2.0])
    assert [(event[0], event[1], event[2]) for event in events] == [(0.0, 0.25, 60), (0.25, 1.0, 62)]


def test_sung_notes_hold_until_the_next_note_but_keep_real_rests():
    events = hold_until_next_note([
        (0.0, 0.2, 60, 90, 0.8), (0.5, 0.6, 62, 90, 0.8),   # breath before the next syllable: hold
        (0.75, 1.0, 64, 90, 0.8), (3.0, 3.25, 65, 90, 0.8),  # two-second rest: keep it
    ], max_gap=0.5)
    assert [round(end - start, 2) for start, end, *_ in events] == [0.5, 0.25, 0.25, 0.25]


def test_instrumental_lead_preserves_repeated_fundamental_and_rest(tmp_path):
    import soundfile as sf
    from app.services.music_engine.melody_extractor import pitch_curve_to_notes, track_instrumental_lead

    sr = 22050
    t = np.arange(sr * 2) / sr
    active = ((t > .1) & (t < .6)) | ((t > 1.3) & (t < 1.8))
    # The second harmonic is louder than A3. The quiet backing continues through the rest.
    y = .02*np.sin(2*np.pi*165*t) + active*(.2*np.sin(2*np.pi*220*t) + .4*np.sin(2*np.pi*440*t))
    stem = tmp_path / "other.wav"
    sf.write(stem, y, sr)
    notes = pitch_curve_to_notes(track_instrumental_lead(stem), max_gap=.03, max_semitone_diff=0)
    assert [n["midi"] for n in notes] == [57, 57]
    assert np.allclose([n["onset"] for n in notes], [.1, 1.3], atol=.05)
    assert np.allclose([n["duration"] for n in notes], [.5, .5], atol=.05)
