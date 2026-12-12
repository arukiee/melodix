"""Inspect a pilot, calibrate the Melodix timebase, or draft GarageBand labels."""

import argparse
from pathlib import Path

import librosa
import numpy as np

from scripts.labels import check_notes, read_capture, write_json


HOP = 128


def candidates(samples, rate):
    return librosa.onset.onset_detect(y=samples, sr=rate, hop_length=HOP, units="time")


def events(clip):
    if clip["dataset"] == "melodix":
        if not clip["played"]:
            raise ValueError("No captured key events")
        return np.array(sorted(note["onset_time"] for note in clip["played"]))
    return np.array([note["onset_time"] for note in clip["expected"]])


def pilot(samples, rate, onsets, clip):
    if clip["kind"] != "pilot":
        raise ValueError("Select a pilot clip")
    times = events(clip)
    if len(times) != 4:
        raise ValueError("Expected four pilot keys")
    matched = sum(np.any((onsets >= key - 0.15) & (onsets <= key + 0.35)) for key in times)
    print(f"Pilot peak {np.max(np.abs(samples)):.4f} · {matched}/4 expected key windows contain a candidate onset")
    if matched != 4 or np.max(np.abs(samples)) < 0.001:
        raise ValueError("Pilot did not show all four attacks. Check speaker routing and mic processing.")
    print("Listen to the WAV and check all four attacks before recording the scored set.")


def calibrate(samples, rate, onsets, clip, source):
    if clip["dataset"] != "melodix" or clip["kind"] != "calibration":
        raise ValueError("Select a Melodix calibration clip")
    check_notes(clip["played"], len(samples) / rate)
    times = events(clip)
    if [note["pitch"] for note in clip["played"]] != [note["pitch"] for note in clip["expected"]]:
        raise ValueError("Calibration keys differ from the written pitch sequence")
    if len(onsets) != len(times) or len(times) != 12:
        raise ValueError(f"Need exactly 12 isolated keys and 12 candidate attacks. Found {len(times)} and {len(onsets)}.")
    offsets = 1000 * (onsets - times)
    if np.any(np.abs(offsets) > 350):
        raise ValueError("At least one attack differs from its key by more than 350 ms; check the take.")
    result = {
        "clip_id": clip["clip_id"], "voice": clip["voice"], "sample_rate": rate,
        "mic_settings": clip["mic_settings"]["applied"], "count": len(offsets),
        "mean_ms": float(offsets.mean()), "std_ms": float(offsets.std(ddof=1)),
        "spread_ms": float(np.ptp(offsets)), "offsets_ms": offsets.tolist(),
    }
    out = source.with_suffix(".calibration.json")
    write_json(out, result)
    print(f"Audio minus key: mean {result['mean_ms']:.2f} ms, sample SD {result['std_ms']:.2f} ms, "
          f"peak-to-peak spread {result['spread_ms']:.2f} ms → {out}")
    if result["spread_ms"] > 50:
        raise ValueError("Spread exceeds 50 ms. Do not trust early/late labels on this setup.")


def draft(samples, rate, onsets, clip, source):
    if clip["dataset"] != "garageband" or clip["annotation"] != "draft":
        raise ValueError("Select an unannotated phone GarageBand recording")
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    template = source.with_suffix(".candidates.txt")
    plot = source.with_suffix(".onsets.png")
    if template.exists() or plot.exists():
        raise ValueError("Draft outputs already exist; keep or move them before trying again")
    duration = len(samples) / rate
    with template.open("x") as handle:
        for i, onset in enumerate(onsets):
            end = min(onset + .3, onsets[i + 1] if i + 1 < len(onsets) else duration)
            handle.write(f"{onset:.6f}\t{end:.6f}\tDRAFT-{i + 1}\n")
    spectrum = np.abs(librosa.stft(samples, n_fft=1024, hop_length=HOP))
    db = librosa.amplitude_to_db(spectrum, ref=np.max)
    figure, axes = plt.subplots(2, 1, sharex=True, figsize=(12, 6), layout="constrained")
    stride = max(1, len(samples) // 25_000)
    axes[0].plot(np.arange(0, len(samples), stride) / rate, samples[::stride], linewidth=.7)
    axes[0].set_ylabel("Amplitude")
    axes[1].imshow(db, origin="lower", aspect="auto", extent=[0, duration, 0, rate / 2], vmin=-80, vmax=0)
    axes[1].set_ylim(0, min(5000, rate / 2))
    axes[1].set(ylabel="Frequency (Hz)", xlabel="Seconds from recording start")
    for axis in axes:
        for onset in onsets:
            axis.axvline(onset, color="orange", alpha=.7, linewidth=.7)
    figure.suptitle(f"{clip['clip_id']} · candidate attacks only")
    figure.savefig(plot, dpi=150)
    plt.close(figure)
    print(f"Draft only: {plot} and {template}. Hand-correct these before validating.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("pilot", "calibrate", "draft"))
    parser.add_argument("capture", type=Path)
    args = parser.parse_args()
    clip, audio, _ = read_capture(args.capture)
    samples, rate = librosa.load(audio, sr=None, mono=True)
    onsets = candidates(samples, rate)
    if args.action == "pilot":
        pilot(samples, rate, onsets, clip)
    elif args.action == "calibrate":
        calibrate(samples, rate, onsets, clip, args.capture)
    else:
        draft(samples, rate, onsets, clip, args.capture)


if __name__ == "__main__":
    main()
