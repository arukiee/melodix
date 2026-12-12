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


def make_midi(path, pitches):
    midi = mido.MidiFile(ticks_per_beat=480)
    track = midi.add_track()
    tempo = mido.bpm2tempo(100)
    track.append(mido.MetaMessage("set_tempo", tempo=tempo))
    track.append(mido.Message("program_change", program=0))
    duration = 480 if len(pitches) == 1 else 336
    events = []
    for index, pitch in enumerate(pitches, 1):
        onset_tick = index * 480
        track.append(mido.Message("note_on", note=pitch, velocity=80, time=480 if index == 1 else 480 - duration))
        track.append(mido.Message("note_off", note=pitch, time=duration))
        events.append({"pitch": pitch, "onset_time": mido.tick2second(onset_tick, 480, tempo),
                       "offset_time": mido.tick2second(onset_tick + duration, 480, tempo)})
    track.append(mido.MetaMessage("end_of_track", time=480))
    midi.save(path)
    return events


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--soundfont", type=Path, required=True)
    parser.add_argument("--out", type=Path, default=Path("data/fluidsynth"))
    parser.add_argument("--fluidsynth", default="fluidsynth")
    args = parser.parse_args()
    soundfont = args.soundfont.resolve(strict=True)
    version = subprocess.check_output([args.fluidsynth, "--version"], text=True).splitlines()[0]
    with soundfont.open("rb") as source:
        digest = hashlib.file_digest(source, "sha256").hexdigest()
    args.out.mkdir(parents=True)
    for clip_id, pitches in CASES.items():
        wav = args.out / f"{clip_id}.wav"
        midi = wav.with_suffix(".mid")
        notes = make_midi(midi, pitches)
        subprocess.run([args.fluidsynth, "-ni", "-C", "0", "-R", "0", "-r", "22050",
                        "-F", str(wav), str(soundfont), str(midi)], check=True, capture_output=True)
        samples, rate = sf.read(wav)
        if not np.isfinite(samples).all() or np.max(np.abs(samples)) < 0.001:
            raise ValueError(f"Invalid render: {clip_id}")
        label = wav.with_suffix(".json")
        write_json(label, {
            "schema_version": 1, "clip_id": clip_id, "dataset": "fluidsynth", "split": "synthetic",
            "kind": "single" if len(pitches) == 1 else "melody", "voice": "sampled",
            "sample_rate": rate, "audio": wav.name, "annotation": "exact", "timebase": "recording",
            "expected": notes, "played": notes, "planted": [], "renderer": version,
            "soundfont": soundfont.name, "soundfont_sha256": digest,
        })
        write_json(wav.with_suffix(".verified.json"), finalized(label))
    print(f"Rendered and validated {len(CASES)} synthetic clips in {args.out}")


if __name__ == "__main__":
    main()
