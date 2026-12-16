"""Clean Basic Pitch events into a monophonic, quantized melody."""

from __future__ import annotations

from typing import Any

import numpy as np


def _scalar_confidence(value: Any) -> float:
    """Normalize Basic Pitch scalar or nested-list confidence values."""
    array = np.asarray(value).reshape(-1)
    return float(array[0]) if array.size else 0.0


def _pyin_pitch(y: np.ndarray, sample_rate: int, start: float, end: float) -> float | None:
    import librosa

    first = max(0, int(start * sample_rate))
    last = min(len(y), max(first + 1, int(end * sample_rate)))
    segment = y[first:last]
    if len(segment) < sample_rate // 20:
        return None
    f0, _, voiced_probability = librosa.pyin(
        segment,
        fmin=librosa.note_to_hz("C2"),
        fmax=librosa.note_to_hz("C7"),
        sr=sample_rate,
        frame_length=2048,
        hop_length=256,
    )
    valid = np.isfinite(f0) & (voiced_probability >= 0.55)
    return float(np.median(f0[valid])) if np.any(valid) else None


def _tempo_grid(y: np.ndarray, sample_rate: int) -> float:
    import librosa

    # Prefer the public feature API so callers/tests can replace the estimator
    # without depending on librosa's legacy beat alias.
    tempo_fn = getattr(librosa.feature, "tempo", None) or librosa.beat.tempo
    tempo = tempo_fn(y=y, sr=sample_rate)
    bpm = float(np.asarray(tempo).reshape(-1)[0]) if np.size(tempo) else 120.0
    return 60.0 / max(40.0, min(240.0, bpm)) / 4.0


def _path_scores(
    slices: list[list[tuple[float, float, int, int, float]]],
) -> list[tuple[float, float, int, int, float]]:
    """Select a globally coherent melody from overlapping transcription notes."""
    paths: list[list[float]] = []
    parents: list[list[int]] = []
    for index, candidates in enumerate(slices):
        scores = []
        links = []
        for event in candidates:
            pitch = int(event[2])
            duration = max(0.0, float(event[1]) - float(event[0]))
            # Basic Pitch confidence is useful but imperfect. Favor mid/high register
            # candidates (melody usually sits above held accompaniment) without
            # enforcing a range; cap the sustain bonus so long chord tones don't win.
            local = 2.0 * _scalar_confidence(event[4]) + min(duration, 0.5) * 0.25
            local += min(max(pitch - 48, 0), 36) * 0.02
            if index == 0:
                scores.append(local)
                links.append(-1)
                continue
            previous = slices[index - 1]
            options = [
                (paths[index - 1][j] - min(abs(pitch - int(prior[2])), 24) * 0.035, j)
                for j, prior in enumerate(previous)
            ]
            best_score, best_parent = max(options)
            scores.append(best_score + local)
            links.append(best_parent)
        paths.append(scores)
        parents.append(links)

    if not slices:
        return []
    cursor = max(range(len(paths[-1])), key=paths[-1].__getitem__)
    selected = []
    for index in range(len(slices) - 1, -1, -1):
        selected.append(slices[index][cursor])
        cursor = parents[index][cursor]
    return list(reversed(selected))


def clean_melody_events(
    note_events: list[tuple[float, float, int, int, float]],
    audio_path: str,
    is_midi: bool = False,
) -> list[tuple[float, float, int, int, float]]:
    """Select a coherent monophonic melody, refine safe pitches, and quantize.

    When *is_midi* is True the input comes from a MIDI file whose pitches are
    already exact, so librosa loading and pYIN correction are skipped.  The
    tempo grid is derived from the MIDI's embedded tempo via pretty_midi.
    """
    if not note_events:
        return []
    if not is_midi:
        # Basic Pitch often adds a short ghost an octave above each piano attack.
        note_events = [
            event for event in note_events
            if not any(
                int(event[2]) - int(other[2]) == 12
                and abs(float(event[0]) - float(other[0])) < 0.05
                and float(event[1]) - float(event[0]) < min(0.15, float(other[1]) - float(other[0]))
                for other in note_events
            )
        ]

    y: np.ndarray | None = None
    onsets: np.ndarray = np.array([])
    sample_rate: int = 22050

    if is_midi:
        import pretty_midi
        pm = pretty_midi.PrettyMIDI(audio_path)
        tempo_changes = pm.get_tempo_changes()
        if tempo_changes[1].size:
            bpm = float(tempo_changes[1][0])
        else:
            bpm = float(pm.estimate_tempo()) if hasattr(pm, "estimate_tempo") else 120.0
        bpm = max(40.0, min(240.0, bpm))
        grid = 60.0 / bpm / 4.0
    else:
        import librosa
        y, sample_rate = librosa.load(audio_path, sr=22050, mono=True)
        grid = _tempo_grid(y, sample_rate)
        onsets = librosa.onset.onset_detect(y=y, sr=sample_rate, units="time")

    boundaries = sorted({float(event[0]) for event in note_events} | {float(event[1]) for event in note_events})
    active_slices = [
        [event for event in note_events if event[0] < end and event[1] > start]
        for start, end in zip(boundaries, boundaries[1:])
    ]
    active_slices = [candidates for candidates in active_slices if candidates]
    path = _path_scores(active_slices)
    selected: list[tuple[float, float, int, int, float]] = []
    sources: list[tuple[float, float, int, int, float]] = []
    previous_event = None

    for (start, end), event in zip(
        [(left, right) for left, right in zip(boundaries, boundaries[1:])
         if any(note[0] < right and note[1] > left for note in note_events)],
        path,
    ):
        # A note picked up after its onset is a held background note showing
        # through a melody gap (e.g. a left-hand chord), not a melody note.
        if event[0] < start - 0.15 and event is not previous_event:
            previous_event = None
            continue
        previous_event = event
        pitch = int(event[2])

        # pYIN assumes one dominant fundamental. Applying it to polyphonic
        # slices can silently replace a valid melody note with a chord tone.
        active_count = sum(note[0] < end and note[1] > start for note in note_events)
        if not is_midi and y is not None and active_count == 1:
            import librosa as _lr
            pyin_hz = _pyin_pitch(y, sample_rate, start, end)
            if pyin_hz is not None:
                pyin_midi = int(round(float(_lr.hz_to_midi(pyin_hz))))
                pitch = max(0, min(127, pyin_midi))

        selected.append((start, end, pitch, int(event[3]), _scalar_confidence(event[4])))
        sources.append(event)

    merged: list[tuple[float, float, int, int, float]] = []
    for index, (start, end, pitch, velocity, confidence) in enumerate(selected):
        # Join slices of one note, and same-pitch fragments with no audible attack
        # (sung notes); a fragment that starts on an attack is a repeated note.
        if merged and merged[-1][2] == pitch and (
            sources[index] is sources[index - 1]
            or (not is_midi and abs(merged[-1][1] - start) < 0.05 and not np.any(np.abs(onsets - start) < 0.05))
        ):
            previous = merged[-1]
            merged[-1] = (previous[0], end, pitch, max(previous[3], velocity), max(previous[4], confidence))
        else:
            merged.append((start, end, pitch, velocity, confidence))

    quantized = []
    for start, end, pitch, velocity, confidence in merged:
        quantized_start = max(0.0, round(start / grid) * grid)
        quantized_end = max(quantized_start + grid, round(end / grid) * grid)
        if quantized and quantized_start < quantized[-1][1] and pitch != quantized[-1][2]:
            quantized_start = quantized[-1][1]
        if quantized_end > quantized_start:
            quantized.append((quantized_start, quantized_end, pitch, velocity, confidence))
    return fit_piano_range(quantized if is_midi else snap_to_key(quantized))


def split_at_loudness_dips(
    events: list[tuple[float, float, int, int, float]],
    loudness,
    times,
    depth: float = 0.35,
    min_part: float = 0.06,
) -> list[tuple[float, float, int, int, float]]:
    """Cut a note where the voice nearly stops and starts again (a repeated syllable on one pitch)."""
    loudness, times = np.asarray(loudness, dtype=float), np.asarray(times, dtype=float)
    split = []
    for start, end, pitch, velocity, confidence in events:
        inside = np.flatnonzero((times > start + min_part) & (times < end - min_part))
        peak = loudness[(times >= start) & (times <= end)].max(initial=0.0)
        cuts = []
        for i in inside:
            window = loudness[max(0, i - 3):i + 4]
            if loudness[i] < depth * peak and loudness[i] == window.min() and (not cuts or times[i] - cuts[-1] > 0.1):
                cuts.append(float(times[i]))
        split.extend((a, b, pitch, velocity, confidence) for a, b in zip([start, *cuts], [*cuts, end]))
    return split


def splits_beats_in_three(onsets, beat: float) -> bool:
    """True for a 6/8 or 12/8 feel: gaps between note starts fit thirds of a beat clearly better than quarters."""
    gaps = np.diff(np.sort(np.asarray(onsets, dtype=float))) / beat
    gaps = gaps[(gaps > 0.05) & (gaps <= 2.0)]
    if len(gaps) < 8:
        return False  # too few notes to tell; keep the straight grid

    def error(divisions):
        return float(np.mean(np.abs(gaps * divisions - np.round(gaps * divisions)) / divisions))

    # A quarter grid is finer, so it already wins on random timing; thirds must also beat it by 20%.
    return error(3) < 0.8 * error(4)


def quantize_to_beats(
    events: list[tuple[float, float, int, int, float]],
    beat_times,
    divisions: int = 4,
) -> list[tuple[float, float, int, int, float]]:
    """Snap notes to subdivisions of the tracked beats, so tempo drift does not smear the grid.

    `divisions` is for a straight beat; a beat that splits in three uses half as many again (4 -> 6, 2 -> 3).
    """
    beats = np.asarray(beat_times, dtype=float)
    if not events or len(beats) < 2:
        return events  # shortcut: no beat found (e.g. a cappella intro only), notes stay unquantized
    step = float(np.median(np.diff(beats)))
    if splits_beats_in_three([event[0] for event in events], step):
        divisions = divisions * 3 // 2
    last_end = max(event[1] for event in events)
    before = beats[0] - step * np.arange(int(beats[0] // step), 0, -1)
    after = beats[-1] + step * np.arange(1, int(max(0.0, last_end - beats[-1]) // step) + 2)
    full = np.concatenate([before, beats, after])
    grid = np.concatenate([np.linspace(a, b, divisions, endpoint=False) for a, b in zip(full, full[1:])] + [full[-1:]])
    snapped = []
    previous_start, previous_end = 0, 0
    for start, end, pitch, velocity, confidence in events:
        first = int(np.abs(grid - start).argmin())
        last = int(np.abs(grid - end).argmin())
        if first < previous_end:
            if last <= previous_end and previous_end - previous_start >= 2:
                # Starts inside a longer previous note: shorten that note so both stay.
                first = max(first, previous_start + 1)
                p_start, _, *rest = snapped[-1]
                snapped[-1] = (p_start, round(float(grid[first]), 6), *rest)
                last = previous_end
            else:
                first = previous_end
                if last <= first:
                    continue  # swallowed by a one-step previous note
        last = min(max(last, first + 1), len(grid) - 1)
        if last <= first:
            continue
        snapped.append((round(float(grid[first]), 6), round(float(grid[last]), 6), pitch, velocity, confidence))
        previous_start, previous_end = first, last
    return snapped


def hold_until_next_note(
    events: list[tuple[float, float, int, int, float]],
    max_gap: float,
) -> list[tuple[float, float, int, int, float]]:
    """A sung pitch fades before the next syllable; on piano the note holds until then, unless a real rest follows."""
    held = []
    for index, (start, end, pitch, velocity, confidence) in enumerate(events):
        following = events[index + 1][0] if index + 1 < len(events) else None
        if following is not None and 0.0 <= following - end <= max_gap:
            end = following
        held.append((start, end, pitch, velocity, confidence))
    return held


_MAJOR_SCALE = (0, 2, 4, 5, 7, 9, 11)
_MINOR_SCALE = (0, 2, 3, 5, 7, 8, 10)


def snap_to_key(
    events: list[tuple[float, float, int, int, float]],
    max_duration: float = 0.25,
) -> list[tuple[float, float, int, int, float]]:
    """Detect the key and move short out-of-key notes (usually pitch-tracking slips) to a neighbouring scale note."""
    from app.services.music_engine.key_detector import KeyDetector

    weights = np.zeros(12)
    for start, end, pitch, _, _ in events:
        weights[pitch % 12] += end - start
    if not events or weights.std() == 0:
        return events
    detector = KeyDetector()
    _, root, scale = max(
        (float(np.corrcoef(np.roll(weights, -root), profile)[0, 1]), root, scale)
        for root in range(12)
        for profile, scale in ((detector.major_profile, _MAJOR_SCALE), (detector.minor_profile, _MINOR_SCALE))
    )
    in_key = {(root + step) % 12 for step in scale}
    snapped = []
    for start, end, pitch, velocity, confidence in events:
        if pitch % 12 not in in_key and end - start < max_duration:
            # Every note outside a major/minor scale has scale notes on both sides; take the one nearer the last note.
            previous = snapped[-1][2] if snapped else pitch
            pitch = min((pitch - 1, pitch + 1), key=lambda p: (p % 12 not in in_key, abs(p - previous)))
        snapped.append((start, end, pitch, velocity, confidence))
    return snapped


def fit_piano_range(
    events: list[tuple[float, float, int, int, float]],
    low: int = 60,
    high: int = 84,
) -> list[tuple[float, float, int, int, float]]:
    """Drop bass leaking in under the tune, then move the tune by octaves into C4-C6 (right hand)."""
    if not events:
        return []
    floor = float(np.median([event[2] for event in events])) - 12
    events = [event for event in events if event[2] >= floor]
    pitches = np.array([event[2] for event in events])
    # Whole-melody octave shift that fits the most notes; smallest shift wins ties.
    shift = max(range(-36, 37, 12), key=lambda s: (np.mean((pitches + s >= low) & (pitches + s <= high)), -abs(s)))
    fitted = []
    for start, end, pitch, velocity, confidence in events:
        pitch += shift
        while pitch < low:
            pitch += 12
        while pitch > high:
            pitch -= 12
        fitted.append((start, end, pitch, velocity, confidence))
    return fitted


def melody_payload(events: list[tuple[float, float, int, int, float]]) -> list[dict[str, Any]]:
    """Return the lesson engine's requested note-event shape."""
    note_names = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
    return [
        {
            "note": f"{note_names[pitch % 12]}{pitch // 12 - 1}",
            "midiNumber": pitch,
            "startTime": round(start, 6),
            "duration": round(end - start, 6),
        }
        for start, end, pitch, _, _ in events
    ]
