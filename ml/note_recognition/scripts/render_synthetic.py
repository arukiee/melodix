"""Render fixed piano MIDI cases with FluidSynth and validate exact MIDI labels."""

import argparse
import hashlib
from pathlib import Path
import subprocess

import mido
import numpy as np
import soundfile as sf

from scripts.labels import finalized, write_json


CASES = {
    **{f"single-{pitch}": [pitch] for pitch in (36, 45, 52, 60, 69, 84)},
    "melody-01": [60, 62, 64, 65, 67, 65, 64, 62],
    "melody-02": [64, 67, 69, 67, 64, 62, 60, 62],
    "melody-03": [67, 67, 64, 64, 62, 62, 60, 60],
    "melody-04": [72, 71, 69, 67, 65, 64, 62, 60, 62, 64, 60],
    "melody-05": [55, 59, 62, 67, 65, 62, 59, 55],
    "melody-06": [52, 55, 59, 64, 65, 64, 60, 55, 52, 55, 59, 62, 64],
}


MISTAKES = ("wrong_pitch", "early", "late", "missed")
MISTAKE_FAMILIES = ("melody-02", "melody-05")
CHORDS = {
    "chord-c": [(60, 64, 67)], "chord-f": [(65, 69, 72)],
    "chord-g": [(67, 71, 74)], "chord-am": [(57, 60, 64)],
}
HOLDOUT = {"single-45", "single-60", "single-84", "melody-04", "melody-05", "melody-06", "chord-g", "chord-am"}


def make_midi(path, pitches, mistake=None):
    midi = mido.MidiFile(ticks_per_beat=480)
    track = midi.add_track()
    tempo = mido.bpm2tempo(100)
    track.append(mido.MetaMessage("set_tempo", tempo=tempo))
    track.append(mido.Message("program_change", program=0))
    duration = 480 if len(pitches) == 1 else 336
    notes = []
    messages = []
    for index, beat_pitches in enumerate(pitches):
        onset = (index + 1) * 480
        if mistake and index == mistake["index"]:
            label = mistake["label"]
            if label == "missed":
                continue
            if label == "wrong_pitch":
                beat_pitches = mistake["pitch"]
            onset += {"early": -192, "late": 192}.get(label, 0)
        for pitch in (beat_pitches,) if isinstance(beat_pitches, int) else beat_pitches:
            offset = onset + duration
            messages += [(onset, True, pitch), (offset, False, pitch)]
            notes.append({"pitch": pitch, "onset_time": mido.tick2second(onset, 480, tempo),
                          "offset_time": mido.tick2second(offset, 480, tempo)})
    previous = 0
    for tick, is_on, pitch in sorted(messages):
        track.append(mido.Message("note_on" if is_on else "note_off", note=pitch, velocity=80, time=tick - previous))
        previous = tick
    track.append(mido.MetaMessage("end_of_track", time=480))
    midi.save(path)
    return notes


def benchmark_cases():
    for clip_id, pitches in {**CASES, **CHORDS}.items():
        yield clip_id, clip_id, pitches, None
        if clip_id not in MISTAKE_FAMILIES:
            continue
        for label in MISTAKES:
            mistake = {"index": 3, "label": label}
            if label == "wrong_pitch":
                mistake["pitch"] = pitches[3] + 1
            yield f"{clip_id}-{label}", clip_id, pitches, mistake


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--soundfont", type=Path, required=True)
    parser.add_argument("--out", type=Path, default=Path("data/fluidsynth_benchmark"))
    parser.add_argument("--fluidsynth", default="fluidsynth")
    args = parser.parse_args()
    soundfont = args.soundfont.resolve(strict=True)
    version = subprocess.check_output([args.fluidsynth, "--version"], text=True).splitlines()[0]
    with soundfont.open("rb") as source:
        digest = hashlib.file_digest(source, "sha256").hexdigest()
    args.out.mkdir(parents=True)
    count = 0
    for clip_id, family, pitches, mistake in benchmark_cases():
        wav = args.out / f"{clip_id}.wav"
        midi = wav.with_suffix(".mid")
        expected_midi = wav.with_suffix(".expected.mid") if mistake else midi
        expected = make_midi(expected_midi, pitches)
        played = make_midi(midi, pitches, mistake) if mistake else expected
        subprocess.run([args.fluidsynth, "-ni", "-C", "0", "-R", "0", "-r", "22050",
                        "-F", str(wav), str(soundfont), str(midi)], check=True, capture_output=True)
        samples, rate = sf.read(wav)
        if not np.isfinite(samples).all() or np.max(np.abs(samples)) < 0.001:
            raise ValueError(f"Invalid render: {clip_id}")
        label = wav.with_suffix(".json")
        write_json(label, {
            "schema_version": 1, "clip_id": clip_id, "dataset": "fluidsynth",
            "split": "holdout" if family in HOLDOUT else "tune", "family": family,
            "kind": clip_id.split("-", 1)[0], "voice": "sampled",
            "sample_rate": rate, "audio": wav.name, "annotation": "exact", "timebase": "recording",
            "expected": expected, "played": played, "planted": [mistake] if mistake else [],
            "expected_midi": expected_midi.name, "played_midi": midi.name, "renderer": version,
            "soundfont": soundfont.name, "soundfont_sha256": digest,
        })
        write_json(wav.with_suffix(".verified.json"), finalized(label))
        count += 1
    print(f"Rendered and validated {count} synthetic clips in {args.out}")


if __name__ == "__main__":
    main()
