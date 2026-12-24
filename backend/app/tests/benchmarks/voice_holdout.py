"""Offline vocadito comparison. Keep the archive and intermediate curves outside the project."""
import csv
import hashlib
import io
import sys
from pathlib import Path
from zipfile import ZipFile

import librosa
import numpy as np
import soundfile as sf

from app.services.music_engine.melody_extractor import CREPE_VOICE_THRESHOLD, pitch_curve_to_notes, track_melody


def pyin(audio):
    y, sr = librosa.load(audio, sr=16000)
    hz, voiced, probability = librosa.pyin(y, sr=sr, fmin=65, fmax=1047, frame_length=2048, hop_length=160)
    return dict(times=np.arange(len(hz)) / 100, frequencies=np.where(voiced, hz, 0), confidence=probability)


def extract(archive, work, worker, stride):
    import torch
    import torchcrepe
    from unittest.mock import patch
    torch.set_num_threads(1)
    for i in range(worker, 41, stride):
        path = work / f"{i}.wav"
        path.write_bytes(archive.read(f"zenodo_data/Audio/vocadito_{i}.wav"))
        torch.manual_seed(i)
        np.random.seed(i)
        np.savez(work / f"{i}-crepe.npz", **track_melody(path, device="cpu"))
        np.savez(work / f"{i}-pyin.npz", **pyin(path))
        if i in (1, 2):
            y, sr = sf.read(path)
            gain = .9 / np.max(np.abs(y)) if i == 1 else .1
            control = work / f"{i}-gain.wav"
            sf.write(control, y * gain, sr, subtype="FLOAT")
            torch.manual_seed(i)
            np.random.seed(i)
            np.savez(work / f"{i}-gain.npz", **track_melody(control, device="cpu"))
        predict = torchcrepe.predict

        def narrower(*args, **kwargs):
            return predict(*args, **dict(kwargs, fmin=65, fmax=1047))

        torch.manual_seed(i)
        np.random.seed(i)
        with patch.object(torchcrepe, "predict", side_effect=narrower):
            np.savez(work / f"{i}-range.npz", **track_melody(path, device="cpu"))
        print("processed", i, flush=True)


def compare_notes(ref, notes, energy, times):
    from mir_eval.transcription import match_notes
    start, pitch, duration = ref.T
    intervals = np.column_stack((start, start + duration))
    actual = np.array([(n["onset"], n["onset"] + n["duration"]) for n in notes]).reshape(-1, 2)
    freq = np.array([440 * 2 ** ((n["midi"] - 69) / 12) for n in notes])
    matches = match_notes(intervals, pitch, actual, freq, offset_ratio=None)
    releases = match_notes(intervals, pitch, actual, freq)
    matched = {a for a, _ in matches}
    # Lyrics have no syllable timestamps. Count adjacent repeated pitches independently.
    midi = np.rint(69 + 12 * np.log2(pitch / 440))
    pairs = np.flatnonzero((np.diff(midi) == 0) & (start[1:] - intervals[:-1, 1] <= .25))
    # Track 7 A2 includes a 1.45 ms note between frames. Use the nearest RMS in that case.
    rms = np.array([np.median(energy[a:b]) if b > a else energy[np.argmin(abs(times - onset))]
                    for (a, b), onset in zip(np.searchsorted(times, intervals), start)])
    quiet = set(np.flatnonzero(rms <= np.percentile(rms, 25)))
    return dict(ref=len(ref), attacks=len(matches), releases=len(releases), quiet=len(quiet),
                quiet_hit=len(quiet & matched), repeats=len(pairs),
                both=sum(i in matched and i+1 in matched for i in pairs))


def frame_counts(hz, estimate):
    voiced = hz > 0
    active = estimate > 0
    both = voiced & active
    correct = np.abs(1200 * np.log2(estimate[both] / hz[both])) < 50
    return dict(voiced=voiced.sum(), rest=(~voiced).sum(), hit=both.sum(),
                false_alarm=(active & ~voiced).sum(), correct=correct.sum())


def score(archive, work):
    from mixed_frames import render
    meta = csv.DictReader(io.TextIOWrapper(archive.open("zenodo_data/vocadito_metadata.csv")))
    writer = None
    for row in meta:
        i = int(row["track_id"])
        singer = row["singer_id"]
        split = "diagnosis" if singer in ("S1", "S2") else "holdout"
        assert (split == "diagnosis") == (i in (1, 2, 3, 8))

        def read(member):
            with archive.open("zenodo_data/Annotations/" + member) as f:
                return np.loadtxt(f, delimiter=",")

        times, hz = read(f"F0/vocadito_{i}_f0.csv").T
        refs = [read(f"Notes/vocadito_{i}_notesA{a}.csv") for a in (1, 2)]
        y, sr = sf.read(work / f"{i}.wav")
        energy = librosa.feature.rms(y=y, frame_length=round(.04 * sr), hop_length=256)[0]
        energy = energy[np.minimum(np.rint(times * sr / 256).astype(int), len(energy)-1)]
        models = ["crepe", "pyin", "range"]
        if i in (1, 2):
            models.append("gain")
        for model in models:
            with np.load(work / f"{i}-{model}.npz") as file:
                curve = dict(file)
            # pYIN's native voiced decision is encoded as zero Hz for unvoiced frames.
            threshold = 0 if model == "pyin" else CREPE_VOICE_THRESHOLD
            idx = np.minimum(np.rint(times * 100).astype(int), len(curve["times"])-1)
            raw = curve["frequencies"][idx]
            active = curve["confidence"][idx] >= threshold
            detected = pitch_curve_to_notes(curve, voice_threshold=threshold, max_gap=.03, max_semitone_diff=0)
            groups = pitch_curve_to_notes(curve, voice_threshold=threshold, max_gap=.03,
                                          max_semitone_diff=0, min_note_duration=0)
            notes = [(n["onset"], n["onset"]+n["duration"], n["midi"], n["velocity"]) for n in detected]
            info = dict(track=i, singer=singer, split=split, register=row["average_pitch"], model=model,
                        groups=len(groups), ungated_correct=frame_counts(hz, raw)["correct"],
                        above_1900=((raw > 1900) & (hz > 0)).sum(),
                        confidence_p95=np.percentile(curve["confidence"][idx][hz > 0], 95),
                        outside=((hz > 0) & ((hz < 65) | (hz > 1047))).sum(), estimated=len(notes),
                        **frame_counts(hz, np.where(active, raw, 0)))
            post = frame_counts(hz, render(times, notes))
            for key in ("hit", "false_alarm", "correct"):
                info["post_"+key] = post[key]
            for a, ref in enumerate(refs, 1):
                for key, value in compare_notes(ref, detected, energy, times).items():
                    info[f"A{a}_{key}"] = value
            if writer is None:
                writer = csv.DictWriter(sys.stdout, fieldnames=info, lineterminator="\n")
                writer.writeheader()
            writer.writerow(info)


if __name__ == "__main__":
    assert hashlib.md5(Path(sys.argv[1]).read_bytes()).hexdigest() == "e066b6e1b977c77fe509155b53b9b2b2"
    with ZipFile(sys.argv[1]) as archive:
        work = Path(sys.argv[2])
        work.mkdir(exist_ok=True)
        if len(sys.argv) == 3:
            assert frame_counts(np.array([220, 0, 440]), np.array([220, 110, 0])) == dict(
                voiced=2, rest=1, hit=1, false_alarm=1, correct=1)
            repeated = compare_notes(np.array([[0, 220, .3], [.3, 220, .3]]),
                                     [dict(onset=0, midi=57, duration=.3)], np.ones(6), np.arange(6) / 10)
            assert repeated["repeats"] == 1 and repeated["both"] == 0 and repeated["releases"] == 1
            score(archive, work)
        else:
            extract(archive, work, int(sys.argv[3]), int(sys.argv[4]))
