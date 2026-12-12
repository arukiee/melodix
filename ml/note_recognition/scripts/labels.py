"""Read recorded notes, check the protocol, and export reference labels."""

import argparse
import json
import math
from pathlib import Path

import soundfile as sf


PLAN = json.loads((Path(__file__).parents[1] / "recorder/plan.json").read_text())
CLIPS = {clip["id"]: clip for clip in PLAN["clips"]}
TOLERANCE = 0.100
MIC = dict(echoCancellation=False, noiseSuppression=False, autoGainControl=False)


def read_json(path):
    return json.loads(Path(path).read_text())


def write_json(path, payload):
    with Path(path).open("x") as handle:
        json.dump(payload, handle, indent=2, allow_nan=False)
        handle.write("\n")


def read_capture(path):
    path = Path(path)
    clip = read_json(path)
    clip_id = clip["clip_id"]
    if clip["schema_version"] != 1 or clip["audio"] != f"{clip_id}.wav" or Path(clip["audio"]).name != clip["audio"]:
        raise ValueError("Expected schema 1 and a local WAV named for this clip")
    if clip_id in CLIPS:
        planned = CLIPS[clip_id]
        for key in ("dataset", "voice", "split", "kind", "placement"):
            if clip[key] != planned[key]:
                raise ValueError(f"{key} differs from recording plan for {clip_id}")
        if clip["planted"] != planned.get("planted", []):
            raise ValueError("Planted mistakes differ from the recording plan")
        expected = planned["notes"]
        if len(expected) != len(clip["expected"]):
            raise ValueError("Expected note count differs from the recording plan")
        for note, (beat, pitch) in zip(clip["expected"], expected):
            start = PLAN["lead_seconds"] + beat * 60 / PLAN["tempo_bpm"]
            end = PLAN["lead_seconds"] + (beat + PLAN["note_beats"]) * 60 / PLAN["tempo_bpm"]
            if note["pitch"] != pitch or not math.isclose(note["onset_time"], start) or not math.isclose(note["offset_time"], end):
                raise ValueError("Expected notes differ from the recording plan")
        if clip["mic_settings"]["requested"] != MIC or any(
            clip["mic_settings"]["applied"].get(key) is not False for key in MIC
        ):
            raise ValueError("Mic processing was not confirmed off; check settings and record again")
    elif clip["dataset"] != "fluidsynth":
        raise ValueError(f"Unknown recording ID {clip_id}")
    audio = path.with_name(clip["audio"])
    info = sf.info(audio)
    if info.samplerate != clip["sample_rate"] or info.frames <= 0:
        raise ValueError("Incorrect sample rate or empty WAV")
    if clip_id in CLIPS and abs(info.duration - CLIPS[clip_id]["seconds"]) > 1 / info.samplerate:
        raise ValueError("WAV duration differs from the recording plan")
    return clip, audio, info.duration


def read_audacity_labels(path):
    notes = []
    for line in Path(path).read_text().splitlines():
        if not line.strip():
            continue
        start, end, pitch = line.split("\t")
        notes.append({"onset_time": float(start), "offset_time": float(end), "pitch": int(pitch)})
    return notes


def check_notes(notes, duration):
    for note in notes:
        pitch = note["pitch"]
        start, end = note["onset_time"], note["offset_time"]
        if type(pitch) is not int or not 0 <= pitch <= 127 or not (
            math.isfinite(start) and math.isfinite(end) and 0 <= start < end <= duration + 1e-6
        ):
            raise ValueError(f"Invalid note or note outside clip: {note}")


def derive_labels(expected, played, planted):
    """Label the controlled performances using the declared phrase order."""
    changes = {item["index"]: item for item in planted}
    mutations = {index: item["label"] for index, item in changes.items()}
    if len(played) != len(expected) - sum(label == "missed" for label in mutations.values()):
        raise ValueError("Played note count differs from protocol. Check the labels or retake.")
    actual = sorted(played, key=lambda note: (note["onset_time"], note["pitch"]))
    labels = []
    cursor = 0
    index = 0
    while index < len(expected):
        first = index
        while index < len(expected) and expected[index]["onset_time"] == expected[first]["onset_time"]:
            index += 1
        count = index - first - sum(mutations.get(i) == "missed" for i in range(first, index))
        chord = iter(sorted(actual[cursor:cursor + count], key=lambda note: note["pitch"]))
        cursor += count
        for i in range(first, index):
            note = expected[i]
            result = mutations.get(i, "correct")
            if result == "missed":
                labels.append({"expected_index": i, "label": "missed", "played": None})
                continue
            played_note = next(chord)
            delta = round(played_note["onset_time"] - note["onset_time"], 9)
            label = ("wrong_pitch" if played_note["pitch"] != note["pitch"]
                     else "early" if delta < -TOLERANCE else "late" if delta > TOLERANCE else "correct")
            if label != result:
                raise ValueError(f"Note {i + 1}: wanted {result}, found {label} ({delta * 1000:.0f} ms)")
            if label == "wrong_pitch" and played_note["pitch"] != changes[i]["pitch"]:
                raise ValueError(f"Note {i + 1}: played pitch differs from the planted substitute")
            labels.append({"expected_index": i, "label": label, "played": played_note})
    return labels


def finalized(path, calibration=None, reviewed=None):
    clip, _, duration = read_capture(path)
    annotation = clip["annotation"]
    if annotation == "draft":
        if clip["dataset"] != "garageband" or reviewed is None:
            raise ValueError("Draft labels are not ground truth. Supply hand-reviewed Audacity TSV labels.")
        clip["played"] = read_audacity_labels(reviewed)
        clip["annotation"] = "manual"
    elif reviewed is not None:
        raise ValueError("Hand-reviewed TSV is only for the GarageBand draft")
    expected_annotation = {"melodix": "automatic", "garageband": "manual", "fluidsynth": "exact"}
    if clip["annotation"] != expected_annotation[clip["dataset"]]:
        raise ValueError("Annotation type does not match the recording source")
    if clip["dataset"] == "melodix":
        if calibration is None or calibration["voice"] != clip["voice"] or calibration["sample_rate"] != clip["sample_rate"]:
            raise ValueError("Matching Melodix voice and sample-rate calibration is required")
        if calibration["mic_settings"] != clip["mic_settings"]["applied"]:
            raise ValueError("Applied microphone settings differ from calibration")
        if calibration["spread_ms"] > 50:
            raise ValueError("Calibration spread is above 50 ms. Follow the protocol before scoring.")
        correction = calibration["mean_ms"] / 1000
        for note in clip["expected"] + clip["played"]:
            note["onset_time"] += correction
            note["offset_time"] += correction
        clip["calibration"] = calibration
    for notes in (clip["expected"], clip["played"]):
        check_notes(notes, duration)
    clip["timebase"] = "recording"
    clip["labels"] = derive_labels(clip["expected"], clip["played"], clip["planted"])
    clip["validated"] = True
    return clip


def audit(directory):
    counts = {}
    files = sorted(Path(directory).rglob("*.verified.json"))
    missing = [path for path in Path(directory).rglob("*.json")
               if path.stem in CLIPS and CLIPS[path.stem]["kind"] == "phrase"
               and not path.with_suffix(".verified.json").exists()]
    if missing:
        raise ValueError("Missing verified labels: " + ", ".join(str(path) for path in sorted(missing)))
    if not files:
        raise ValueError("No verified label files found")
    seen = set()
    for path in files:
        verified = read_json(path)
        raw_path = path.with_name(path.name.removesuffix(".verified.json") + ".json")
        raw, _, duration = read_capture(raw_path)
        if raw["clip_id"] in seen:
            raise ValueError(f"Duplicate clip {raw['clip_id']}")
        seen.add(raw["clip_id"])
        for key in ("clip_id", "dataset", "voice", "split", "audio", "sample_rate", "planted"):
            if verified[key] != raw[key]:
                raise ValueError(f"{path}: {key} changed from capture")
        expected_annotation = {"melodix": "automatic", "garageband": "manual", "fluidsynth": "exact"}
        if not verified.get("validated") or verified["annotation"] != expected_annotation[raw["dataset"]] or verified["timebase"] != "recording":
            raise ValueError(f"{path}: requires finalized labels")
        for notes in (verified["expected"], verified["played"]):
            check_notes(notes, duration)
        if verified["labels"] != derive_labels(verified["expected"], verified["played"], verified["planted"]):
            raise ValueError(f"{path}: stale mistake labels")
        count, seconds = counts.get((verified["dataset"], verified["split"]), (0, 0))
        counts[verified["dataset"], verified["split"]] = count + 1, seconds + duration
    for (dataset, split), (count, seconds) in sorted(counts.items()):
        print(f"{dataset} / {split}: {count} clips, {seconds / 60:.2f} min")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path, nargs="?")
    parser.add_argument("--audit", type=Path, help="Check every finalized label under this directory")
    parser.add_argument("--calibration", type=Path)
    parser.add_argument("--reviewed", type=Path, help="Audacity label TSV with hand-marked bounds and MIDI pitch")
    args = parser.parse_args()
    if args.audit is not None:
        audit(args.audit)
        return
    if args.capture is None:
        parser.error("supply a capture JSON or --audit DIRECTORY")
    clip = finalized(args.capture, read_json(args.calibration) if args.calibration else None, args.reviewed)
    out = args.capture.with_suffix(".verified.json")
    write_json(out, clip)
    print(f"Validated {clip['clip_id']}: {len(clip['expected'])} expected, {len(clip['played'])} played → {out}")


if __name__ == "__main__":
    main()
