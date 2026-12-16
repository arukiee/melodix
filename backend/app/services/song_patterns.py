"""Song mistake patterns from practice_note_results: rules and counts, no learned model.

Every "weak" here is student_summary.skill_strength, the same rule as note mastery.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime
from statistics import median

from sqlalchemy.orm import Session

from app.core.mastery_config import (
    SONG_BAR_MIN_SESSIONS, SONG_BAR_TIMING_MS, SONG_BAR_TIMING_SHARE, SONG_CONFUSION_MIN, SONG_CONFUSION_SHARE,
    SONG_HAND_MIN_ANSWERS, SONG_MIN_NOTE_RESULTS, SONG_MIN_SESSIONS, SONG_RELATIVE_GAP, SONG_SESSION_MIN_TIMED,
    SONG_TEMPO_DRIFT,
)
from app.models.practice_note_result import PracticeNoteResult
from app.models.practice_session import PracticeSession
from app.models.transcription_note import TranscriptionNote
from app.services.exercise_mastery import pitch_name
from app.services.student_summary import skill_strength


def interval_class(semitones: int) -> str:
    size = abs(semitones)
    kind = "repeat" if size == 0 else "step" if size <= 2 else "skip" if size <= 4 else "leap" if size <= 7 else "big leap"
    return kind if size == 0 else f"{kind} {'up' if semitones > 0 else 'down'}"


def _skills(groups: dict, now: datetime, **extra) -> list[dict]:
    items = [{"key": key, **extra.get(key, {}), **skill_strength(rows, now)} for key, rows in groups.items()]
    return sorted(items, key=lambda item: (not item["review_due"], item["strength"], str(item["key"])))


def _drift(points: list[tuple[float, float]]) -> float | None:
    """Least-squares slope of offset (s) against song time (s): 0.1 means 10% slower than the song."""
    if len(points) < SONG_SESSION_MIN_TIMED:
        return None
    mean_t = sum(t for t, _ in points) / len(points)
    mean_o = sum(o for _, o in points) / len(points)
    spread = sum((t - mean_t) ** 2 for t, _ in points)
    return None if spread == 0 else sum((t - mean_t) * (o - mean_o) for t, o in points) / spread


def song_mistake_patterns(db: Session, user_id, song_id, now: datetime) -> dict:
    rows = db.query(PracticeNoteResult, PracticeSession.id).join(
        PracticeSession, PracticeSession.id == PracticeNoteResult.practice_session_id,
    ).filter(PracticeSession.user_id == user_id, PracticeSession.song_id == song_id).all()
    sessions = {session_id for _, session_id in rows}
    report = {
        "song_id": str(song_id), "sessions": len(sessions), "note_results": len(rows),
        "linked_note_results": sum(row.transcription_note_id is not None for row, _ in rows),
        "minimum": {"sessions": SONG_MIN_SESSIONS, "note_results": SONG_MIN_NOTE_RESULTS},
        "enough_data": len(sessions) >= SONG_MIN_SESSIONS and len(rows) >= SONG_MIN_NOTE_RESULTS,
        "bars": [], "intervals": [], "hands": [], "timing": {"label": "not enough data", "tempo_drift": None, "bars": []},
        "confusions": [],
    }
    if not report["enough_data"]:
        return report

    answer = {row.id: (row.created_at, row.result_type == "correct") for row, _ in rows}
    song_accuracy = sum(correct for _, correct in answer.values()) / len(answer)

    # Confusions need no song-note link.
    mistakes = Counter(row.expected_pitch for row, _ in rows if row.result_type != "correct")
    pairs = Counter((row.expected_pitch, row.played_pitch) for row, _ in rows
                    if row.result_type == "wrong_pitch" and row.played_pitch is not None)
    report["confusions"] = [
        {"expected": pitch_name(expected), "played": pitch_name(played), "expected_midi": expected,
         "played_midi": played, "count": count,
         "share_of_mistakes": count / mistakes[expected]}
        for (expected, played), count in pairs.most_common()
        if count >= SONG_CONFUSION_MIN and count / mistakes[expected] >= SONG_CONFUSION_SHARE
    ]

    note_ids = {row.transcription_note_id for row, _ in rows} - {None}
    notes = {note.id: note for note in db.query(TranscriptionNote).filter(TranscriptionNote.id.in_(note_ids))} if note_ids else {}
    if not notes:
        return report
    # The note before each one in the same hand, for intervals.
    lines = defaultdict(list)
    for note in db.query(TranscriptionNote).filter(
            TranscriptionNote.transcription_id.in_({note.transcription_id for note in notes.values()})):
        lines[(note.transcription_id, note.hand)].append(note)
    previous = {}
    for line in lines.values():
        line.sort(key=lambda note: (note.start_time, note.sequence_index))
        previous.update({later.id: earlier for earlier, later in zip(line, line[1:])})

    bars, bar_sessions, intervals, hands = defaultdict(list), defaultdict(set), defaultdict(list), defaultdict(list)
    timed = defaultdict(list)
    for row, session_id in rows:
        note = notes.get(row.transcription_note_id)
        if note is None:
            continue
        if note.measure_number is not None:
            bars[note.measure_number].append(answer[row.id])
            bar_sessions[note.measure_number].add(session_id)
        if note.id in previous:
            intervals[interval_class(note.midi_number - previous[note.id].midi_number)].append(answer[row.id])
        hands[note.hand or "RIGHT"].append(answer[row.id])
        if row.timing_offset_ms is not None:
            timed[session_id].append((note.start_time, row.timing_offset_ms / 1000, note.measure_number))

    report["bars"] = _skills({bar: rows for bar, rows in bars.items()
                              if len(bar_sessions[bar]) >= SONG_BAR_MIN_SESSIONS}, now)
    report["intervals"] = [
        {**item, "weak": item["review_due"] and item["accuracy"] <= song_accuracy - SONG_RELATIVE_GAP}
        for item in _skills(intervals, now)
    ]
    hand_items = _skills({hand: rows for hand, rows in hands.items() if len(rows) >= SONG_HAND_MIN_ANSWERS}, now)
    for item in hand_items:
        others = [other["accuracy"] for other in hand_items if other["key"] != item["key"]]
        item["weak"] = bool(others) and item["review_due"] and item["accuracy"] <= others[0] - SONG_RELATIVE_GAP
    report["hands"] = hand_items

    # Timing: each session's pace (slope) is taken out first, so a late start or a slow
    # tempo is not read as every note being late. What is left is per-bar early/late.
    slopes, residuals = [], defaultdict(list)
    for points in timed.values():
        slope = _drift([(t, o) for t, o, _ in points])
        if slope is None:
            continue
        slopes.append(slope)
        intercept = median(o - slope * t for t, o, _ in points)
        for t, o, bar in points:
            if bar is not None:
                residuals[bar].append((o - slope * t - intercept) * 1000)
    if len(slopes) >= 2:
        drift = median(slopes)
        report["timing"]["tempo_drift"] = drift
        report["timing"]["label"] = ("rushing" if drift <= -SONG_TEMPO_DRIFT
                                     else "dragging" if drift >= SONG_TEMPO_DRIFT else "steady")
        for bar, values in sorted(residuals.items()):
            if len(values) < SONG_SESSION_MIN_TIMED:
                continue
            middle = median(values)
            side = [v < 0 for v in values] if middle < 0 else [v > 0 for v in values]
            if abs(middle) >= SONG_BAR_TIMING_MS and sum(side) / len(values) >= SONG_BAR_TIMING_SHARE:
                report["timing"]["bars"].append({"bar": bar, "median_offset_ms": round(middle),
                                                 "label": "early" if middle < 0 else "late", "timed_notes": len(values)})
    return report


REVIEW_ROUNDS = 7      # same mix as /practice/adaptive: 7 rounds on weak items ...
CONFIDENCE_ROUNDS = 3  # ... then 3 on bars the learner already plays well


def song_review_rounds(db: Session, user_id, song, now: datetime) -> dict:
    """Practice rounds for one song from its mistake patterns. Each round names song note ids."""
    from app.services.music_engine.curriculum import _to_event
    from app.services.music_engine.practice_session_service import _get_song_notes, get_easy_key_notes

    report = song_mistake_patterns(db, user_id, song.id, now)
    if not report["enough_data"]:
        return {"title": "Not enough data yet", "rounds": [], "patterns": report}
    # The same notes practice plays: the easy key when the song has learnable levels.
    notes = get_easy_key_notes(db, song) or _get_song_notes(db, song)
    notes = [note for note in notes if getattr(note, "id", None) is not None]
    by_bar_order = sorted(notes, key=lambda note: (note.start_time, note.sequence_index))
    by_bar = defaultdict(list)
    for note in by_bar_order:
        by_bar[note.measure_number].append(note)

    def bar_notes(bar, hand=None):
        lead_in = [n for n in by_bar.get(bar - 1, []) if hand in (None, n.hand)][-1:]
        return lead_in + [n for n in by_bar.get(bar, []) if hand in (None, n.hand)]

    def played(chosen, **round_):
        """A round names its song notes and carries them as playable events starting at 0 s."""
        base = chosen[0].start_time if chosen else 0.0
        return {**round_, "note_ids": [n.id for n in chosen], "events": [_to_event(n, base) for n in chosen]}

    def spaced(pitch_pairs, repeat):
        """Events for a drill of note pairs, one note a second, each pair `repeat` times."""
        from app.services.music_engine.transcription_service import midi_to_note_name
        sequence = [pitch for pair in pitch_pairs for _ in range(repeat) for pitch in pair]
        return [{"note": midi_to_note_name(pitch), "relative_time": float(i), "duration": 0.8, "hand": "right",
                 "note_id": None} for i, pitch in enumerate(sequence)]

    weak_bars = [item["key"] for item in report["bars"] if item["review_due"]]
    rounds = []
    for bar in weak_bars:
        rounds.append(played(bar_notes(bar), type="loop_bar", bar=bar, loops=3, tempo_percent=[60, 80]))
    timing = report["timing"]
    if timing["label"] in ("rushing", "dragging"):
        bars = [item["bar"] for item in timing["bars"]] or weak_bars[:2]
        for bar in bars:
            rounds.append(played(bar_notes(bar), type="slow_tempo", bar=bar, reason=timing["label"], tempo_percent=[60]))
    for hand in (item for item in report["hands"] if item.get("weak")):
        for bar in weak_bars[:2]:
            rounds.append(played(bar_notes(bar, hand["key"]), type="one_hand", hand=hand["key"], bar=bar, tempo_percent=[60]))
    song_pairs = defaultdict(list)  # the song's own note pairs, by interval class, same hand
    for hand in {n.hand for n in notes}:
        line = [n for n in by_bar_order if n.hand == hand]
        for earlier, later in zip(line, line[1:]):
            song_pairs[interval_class(later.midi_number - earlier.midi_number)].append((earlier.midi_number, later.midi_number))
    for interval in (item for item in report["intervals"] if item.get("weak")):
        pitch_pairs = list(dict.fromkeys(song_pairs[interval["key"]]))[:5]
        rounds.append({"type": "leap_drill", "interval": interval["key"], "repeat": 3,
                       "note_ids": [], "events": spaced(pitch_pairs, 3)})
    for confusion in report["confusions"]:
        pair = (confusion["expected_midi"], confusion["played_midi"])
        rounds.append({"type": "confusion_pair", "expected": confusion["expected"], "played": confusion["played"],
                       "repeat": 5, "note_ids": [], "events": spaced([pair], 5)})
    if not rounds:
        return {"title": "Nothing to review right now", "rounds": [], "patterns": report}
    strong = [item["key"] for item in report["bars"] if not item["review_due"]]
    confidence = [played(bar_notes(bar), type="confidence_bar", bar=bar, tempo_percent=[100])
                  for bar in sorted(strong, key=lambda bar: -next(i["strength"] for i in report["bars"] if i["key"] == bar))]
    return {"title": f"Practise {song.title}", "rounds": rounds[:REVIEW_ROUNDS] + confidence[:CONFIDENCE_ROUNDS],
            "patterns": report}
