"""Section 1 Standard. All event times are milliseconds from the downbeat."""
import hashlib
import json
from typing import Literal
from uuid import UUID

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field

from app.services.exercise_mastery import pitch_name
from app.services.music_engine.note_alignment import align_notes


class StartSong(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: str = Field(min_length=64, max_length=64)
    tolerance_ms: Literal[100, 150, 250]


class Press(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)
    id: int = Field(ge=0, lt=1000)
    pitch: int = Field(ge=21, le=108)
    down_ms: float
    up_ms: float | None


class Performance(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    take_id: UUID
    elapsed_ms: float = Field(strict=True, gt=0, le=600000)
    presses: list[Press] = Field(min_length=1, max_length=1000)


def song_version(song):
    data = [str(song.id), song.bpm, song.time_signature, song.golden_midi]
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


def score_performance(golden, performance, tolerance):
    end = golden[-1]["start_ms"] + golden[-1]["duration_ms"]
    if not end <= performance.elapsed_ms <= end + 2500:
        raise HTTPException(422, "Play through the last note before finishing.")
    played, releases = [], {}
    for i, press in enumerate(performance.presses):
        down, up = press.down_ms, press.up_ms
        if (press.id != i or not -tolerance <= down <= performance.elapsed_ms
                or (i and down < performance.presses[i - 1].down_ms)
                or down < releases.get(press.pitch, -tolerance)
                or (up is not None and not down < up <= performance.elapsed_ms)):
            raise HTTPException(422, "Invalid key timing or press order. Play the song again.")
        releases[press.pitch] = up if up is not None else float("inf")
        played.append({"note": pitch_name(press.pitch), "onset": down / 1000})

    reference = [{"note": pitch_name(n["midi"]), "onset": n["start_ms"] / 1000} for n in golden]
    results, extras = [], []
    pitch_hits = timing_hits = misses = 0
    for pair in align_notes(played, reference, gap_cost=0.75, exact_pitch=True):
        i, j = pair.reference_index, pair.played_index
        if i is None:
            extras.append(j)
            continue
        if j is None:
            misses += 1
            results.append({"outcome": "missed"})
            continue
        note, key = golden[i], performance.presses[j]
        offset = key.down_ms - note["start_ms"]
        right = key.pitch == note["midi"]
        timely = abs(offset) <= tolerance
        pitch_hits += right
        timing_hits += timely
        outcome = "wrong" if not right else "correct" if timely else "early" if offset < 0 else "late"
        hold = None
        duration = note["duration_ms"]
        if right and key.up_ms is not None and duration >= 300:
            held = key.up_ms - key.down_ms
            hold = "short" if held < 0.6 * duration else "long" if held > 1.5 * duration + 250 else "ok"
        results.append({"outcome": outcome, "played": played[j]["note"], "press_id": j,
                        "offset_ms": offset, "hold": hold})
    # Preserve Course's 70/30 grade. Extra attacks and hold lengths are feedback only.
    total = len(golden)
    return {"score": (700 * pitch_hits + 300 * timing_hits + total // 2) // total,
            "pitch_hits": pitch_hits, "timing_hits": timing_hits, "misses": misses,
            "pitch_misses": total - pitch_hits - misses, "note_results": results, "extra_press_ids": extras}
