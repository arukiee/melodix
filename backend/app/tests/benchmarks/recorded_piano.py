"""Opt-in MAESTRO v3 benchmark. Run from backend with PYTHONPATH=. and WAV, MIDI paths."""
import hashlib
import os
import sys
import tempfile
from time import process_time
import uuid
from pathlib import Path
from unittest.mock import patch

import numpy as np
from mir_eval.transcription import match_notes
import pretty_midi
import soundfile as sf
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

os.environ["DATABASE_URL"] = "sqlite://"
from app.api import import_song
from app.core.database import Base
from app.services.music_engine import melody_extractor
from app.services.music_engine.practice_session_service import curriculum_for_song


def compare(stage, notes, reference, pedal=None, sustained=None):
    def arrays(events):
        pitches, starts, ends = np.array(sorted(events)).reshape(-1, 3).T
        return np.column_stack((starts, ends)), pretty_midi.note_number_to_hz(pitches)

    expected, pitch = arrays(reference)
    actual, played = arrays(notes)
    counts = []
    for ratio in (None, 0.2):
        matches = match_notes(expected, pitch, actual, played, offset_ratio=ratio)
        count = len(matches)
        counts.append(count)
        print(stage, "attack" if ratio is None else "release", "TP/FN/FP", count,
              len(reference) - count, len(notes) - count, "P/R", round(count / max(1, len(notes)), 3), round(count / len(reference), 3), "F1", round(2 * count / (len(notes) + len(reference)), 3))
        if matches and ratio is None:
            errors = np.array([actual[j] - expected[i] for i, j in matches]) * 1000
            print("attack pairs onset/offset MAE ms", np.round(np.mean(abs(errors), axis=0), 1))
            ordered = sorted(matches, key=lambda pair: expected[pair[0], 0])
            ends = [actual[j, 0] - expected[i, 0] for i, j in (ordered[0], ordered[-1])]
            print("first-to-last matched onset drift ms", round(1000 * (ends[1] - ends[0]), 1))
            if stage.startswith("raw "):
                paired = {i for i, _ in matches}
                order = np.argsort(expected[:, 0])
                repeats = [(a, b) for a, b in zip(order, order[1:]) if pitch[a] == pitch[b]]
                gaps = [(expected[a, 1]+.05, expected[b, 0]-.05) for a, b in zip(order, order[1:])
                        if expected[b, 0] - expected[a, 1] >= .5]
                clear = sum(not np.any((actual[:, 0] < end) & (actual[:, 1] > start)) for start, end in gaps)
                print("repeat pairs", sum(a in paired and b in paired for a, b in repeats), "/", len(repeats),
                      "clear rests", clear, "/", len(gaps))
            if sustained is not None:
                # Diagnostic only. Keep the same onset pairs and MIDI key-up scoring.
                extended = [(i, j) for i, j in matches if sustained[i] > expected[i, 1]]
                if extended:
                    ends = np.array([[expected[i, 1], sustained[i]] for i, _ in extended])
                    delta = np.array([actual[j, 1] for _, j in extended])[:, None] - ends
                    print("pedal-extended pairs", len(extended), "key-up / pedal MAE ms",
                          np.round(np.mean(abs(delta), axis=0) * 1000, 1))
            if pedal is not None:
                repeats = {i for i, (p, t, _) in enumerate(reference) if i and p == reference[i-1][0]
                           and 0 <= t - reference[i-1][2] <= 0.2}
                print("same pitch after <=200 ms gap", len(repeats.intersection(i for i, _ in matches)), "/", len(repeats))
                extra = sorted(notes)
                for _, j in sorted(matches, key=lambda pair: -pair[1]):
                    extra.pop(j)
                print("extras", " ".join(f"{p}@{t:.3f}" for p, t, _ in extra))
                print("signed offset ms (pitch, error, CC64 at release)",
                      [(reference[i][0], round(e), pedal[i]) for (i, _), e in zip(matches, errors[:, 1])])
    return [len(reference), len(notes), *counts, abs(errors[:, 1]).sum() if counts[0] else 0]


def join_weak_splits(events):
    # Only join a quieter, exactly contiguous segment. Never bridge a rest.
    joined = []
    previous = 0.0
    for p, start, end, amplitude in sorted(events):
        if joined and joined[-1][0] == p and joined[-1][2] == start and amplitude < previous:
            joined[-1] = (p, joined[-1][1], end)
        else:
            joined.append((p, start, end))
        previous = amplitude
    return joined


def experiment(clip, ref, pedal, sustained=None):
    from basic_pitch.inference import predict

    before = process_time()
    _, _, events = predict(str(clip), onset_threshold=0.50, frame_threshold=0.30,
                           minimum_note_length=50.0, minimum_frequency=27.5, maximum_frequency=4186.1)
    events = [(int(n[2]), float(n[0]), float(n[1]), float(n[3])) for n in events]
    raw = [n[:3] for n in events]
    decoded = process_time()
    joined = join_weak_splits(events)
    print("CPU inference s / additional join ms", round(decoded - before, 3), round(1000 * (process_time() - decoded), 3))
    return np.array([compare("baseline", raw, ref, pedal, sustained),
                     compare("joined", joined, ref, pedal, sustained)])


def run(wav, midi, folder):
    for path, digest in [
        (wav, "e57fe6d33ac8026359fc16888ec47e7e26c254dc73a237adc98a2bd23d7d71bd"),
        (midi, "e2ba82596c757411e06ee2ca182567c02dd2e7ebe2ef7f1b18dc8e40044428eb"),
    ]:
        if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError(f"Expected the unmodified MAESTRO v3 Track12 file: {path}")
    score = pretty_midi.PrettyMIDI(str(midi))
    audio, rate = sf.read(wav)
    clips = [(0, 5.5, 9), (8.69, 13, 12)]
    testing = "--splits" in sys.argv
    if testing:
        assert join_weak_splits([(60, 0, 1, .8), (60, 1, 2, .4), (60, 2, 3, .7),
                                 (60, 3.1, 4, .2), (64, 1, 2, .1)]) == [
            (60, 0, 2), (60, 2, 3), (60, 3.1, 4), (64, 1, 2)]
        clips.extend([(16.09, 26.22, 33), (26.22, 34.65, 24), (34.65, len(audio) / rate, 32)])
    totals = np.zeros((2, 5))
    for start, end, count in clips:
        ref = sorted((n.pitch, float(n.start) - start, min(float(n.end), end) - start)
                     for inst in score.instruments for n in inst.notes if start <= n.start < end)
        assert len(ref) == count
        print("excerpt", start, end)
        clip = folder / "piano.wav"
        sf.write(clip, audio[round(start * rate):round(end * rate)], rate)
        if not testing:
            measure(clip, folder, ref)
            continue
        pedal = ["cut" if off >= end - start else next((cc.value for cc in reversed(score.instruments[0].control_changes)
                       if cc.number == 64 and cc.time <= start + off), 0) for _, _, off in ref]
        result = experiment(clip, ref, pedal)
        if start >= 16:
            totals += result
    if testing:
        report(totals)


def report(totals):
    for label, (n, predicted, attacks, releases, error) in zip(("baseline", "joined"), totals):
        print("held out", label, n, predicted, attacks, releases, "offset MAE", round(error / attacks, 1))
        for hits in (attacks, releases):
            print("P/R/F1", np.round([hits / predicted, hits / n, 2 * hits / (n + predicted)], 3))


def independent(folder, schubert_wav, schubert_midi, debussy_wav, debussy_midi):
    totals = np.zeros((2, 5))
    for year, wav, midi, count, pcm_sha, midi_sha in [
        (2006, schubert_wav, schubert_midi, 259,
         "9d14e885f47f01a414081e5a23e6e369cf6d1156f127f693f5d8e1f67534734c",
         "c0a8a33b0a524a36df510d38900db6cf81e3b81b5e4969e65f8412fee7fdb564"),
        (2018, debussy_wav, debussy_midi, 22,
         "37b8c0889c3178d001619f4dc0582bdb27109914189f8d5b03df52df76b52671",
         "c4326466835067c258adbec7c6343a8346a7a71a393854e24f617f6a94ef0cb5"),
    ]:
        audio, rate = sf.read(wav, frames=20 * sf.info(wav).samplerate, dtype="int16")
        if hashlib.sha256(audio.astype("<i2").tobytes()).hexdigest() != pcm_sha or hashlib.sha256(midi.read_bytes()).hexdigest() != midi_sha:
            raise ValueError(f"Expected MAESTRO v3 {year} original MIDI and first 20 seconds of PCM")
        inst = pretty_midi.PrettyMIDI(str(midi)).instruments[0]
        ref = sorted((n.pitch, float(n.start), min(float(n.end), 20)) for n in inst.notes if n.start < 20)
        assert len(ref) == count
        cc = [(0, 0)] + [(float(c.time), c.value) for c in inst.control_changes if c.number == 64 and c.time < 20]
        cc.append((20, 0))
        print(year, "pedal down s", sum(b-a for (a, value), (b, _) in zip(cc, cc[1:]) if value >= 64))
        pedal, sustained = [], []
        for pitch, _, end in ref:
            value = next(v for t, v in reversed(cc) if t <= end)
            pedal.append("cut" if end == 20 else value)
            if value >= 64:
                lift = next(t for t, v in cc if t > end and v < 64)
                end = next((t for p, t, _ in ref if p == pitch and end <= t < lift), lift)
            sustained.append(end)
        assert all(off <= tail <= 20 for (_, _, off), tail in zip(ref, sustained))
        clip = folder / "piano.wav"
        sf.write(clip, audio, rate)
        totals += experiment(clip, ref, pedal, sustained)
    report(totals)


def measure(clip, folder, ref, *, check_lead=False):
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    app = FastAPI()
    app.include_router(import_song.router)
    with Session(engine) as db, patch.object(import_song, "STEM_CACHE_DIR", folder):
        user = import_song.User(id=uuid.uuid4(), email="benchmark@example.test", full_name="Benchmark")
        db.add(user)
        db.commit()
        app.dependency_overrides[import_song.get_db] = lambda: db
        app.dependency_overrides[import_song.get_current_user] = lambda: user
        extract = melody_extractor.pitch_curve_to_notes

        lead = []

        def capture(*args, **kwargs):
            notes = list(extract(*args, **kwargs))
            lead.extend((n["midi"], n["onset"], n["onset"] + n["duration"]) for n in notes)
            compare("raw lead", lead, ref)
            return notes

        from basic_pitch.inference import predict

        raw = []

        def piano(*args, **kwargs):
            result = predict(*args, **kwargs)
            raw.extend((n[2], n[0], n[1]) for n in result[2])
            compare("raw piano", raw, ref)
            return result

        for solo in (False, True):
            with patch.object(melody_extractor, "pitch_curve_to_notes", side_effect=capture) as vocal, \
                    patch("basic_pitch.inference.predict", side_effect=piano) as direct:
                result = TestClient(app).post("/api/v1/import/audio", params={"piano": solo},
                                              files={"file": (clip.name, clip.read_bytes(), "audio/wav")})
                assert (direct if solo else vocal).called
            if result.status_code == 422 and not check_lead:
                print("no lesson", result.json()["detail"])
                continue
            result.raise_for_status()
            song, lesson = curriculum_for_song(db, uuid.UUID(result.json()["song_id"]))
            print("estimated BPM", song.bpm)
            stored = [(n.midi_number, n.start_time, n.end_time) for t in db.query(import_song.Transcription)
                      .filter_by(song_id=song.id) for n in t.notes]
            compare("stored", stored, ref)
            events = lesson["levels"][-1]["missions"][-1]["expectedEvents"]
            generated = [(pretty_midi.note_name_to_number(e["note"]), e["relative_time"],
                          e["relative_time"] + e["duration"]) for e in events]
            compare("full lesson", generated, ref)
            if solo or check_lead:
                assert np.allclose(sorted(raw if solo else lead), sorted(stored), rtol=0, atol=0.000002)
                assert np.allclose(sorted(stored), sorted(generated), rtol=0, atol=0.000002)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        if sys.argv[1] == "--independent":
            independent(Path(tmp), *map(Path, sys.argv[2:]))
        else:
            run(Path(sys.argv[1]), Path(sys.argv[2]), Path(tmp))
