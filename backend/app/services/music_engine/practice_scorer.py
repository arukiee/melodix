"""Pure scoring helpers for a played phrase."""
from __future__ import annotations

import statistics
from typing import Any, Dict, List, Optional

from app.services.music_engine.note_alignment import align_notes, _pitch_distance
from app.services.music_engine.score_constants import TIMING_ERROR_THRESHOLD_S

NoteEvent = Dict[str, Any]


class SegmentScore:
    def __init__(self, segment_id: str, accuracy_score: float, expressiveness_score: Optional[float], error_tags: List[Dict[str, Any]]):
        self.segment_id = segment_id
        self.accuracy_score = accuracy_score
        self.expressiveness_score = expressiveness_score
        self.error_tags = error_tags

    def to_dict(self) -> Dict[str, Any]:
        return {"segment_id": self.segment_id, "accuracy_score": round(self.accuracy_score, 4),
                "expressiveness_score": round(self.expressiveness_score, 3) if self.expressiveness_score is not None else None,
                "error_tags": self.error_tags}


def _timing_expressiveness(aligned: List[tuple[NoteEvent, NoteEvent]]) -> Optional[float]:
    """Real timing consistency (0–5); unavailable without at least three aligned notes."""
    pairs = sorted(aligned, key=lambda pair: float(pair[1].get("onset", 0)))
    if len(pairs) < 3:
        return None
    offsets = [float(played.get("onset", 0)) - float(reference.get("onset", 0)) for reference, played in pairs]
    return round(max(0.0, 5.0 * (1.0 - min(1.0, statistics.pstdev(offsets) / 0.25))), 3)


MIN_JUDGED_HOLD_S = 0.3  # shorter notes are not judged on release: a quick tap is fine


def hold_tag(reference: NoteEvent, played: NoteEvent) -> Optional[str]:
    """held_short below 60% of the note, held_long once it runs half the note (plus 0.25 s) past its end."""
    expected, held = reference.get("duration"), played.get("duration")
    if expected is None or held is None or float(expected) < MIN_JUDGED_HOLD_S:
        return None
    if float(held) < 0.6 * float(expected):
        return "held_short"
    if float(held) > 1.5 * float(expected) + 0.25:
        return "held_long"
    return None


def score_segment(segment_id: str, student_notes: List[NoteEvent], reference_notes: List[NoteEvent]) -> SegmentScore:
    alignment = align_notes(student_notes, reference_notes)
    errors: List[Dict[str, Any]] = []
    aligned_pairs: List[tuple[NoteEvent, NoteEvent]] = []
    correct = extras = 0
    for position, pair in enumerate(alignment):
        ref = reference_notes[pair.reference_index] if pair.reference_index is not None else None
        stu = student_notes[pair.played_index] if pair.played_index is not None else None
        if ref is None:
            classification, tags = "extra", ["extra"]
            extras += 1
        elif stu is None:
            classification, tags = "missed", ["missed", "pitch_error"]
        else:
            aligned_pairs.append((ref, stu))
            offset = float(stu.get("onset", 0)) - float(ref.get("onset", 0))
            distance = _pitch_distance(ref, stu)
            if distance:
                classification, tags = "wrong_pitch", ["wrong_pitch", "pitch_error"]
            elif abs(offset) > TIMING_ERROR_THRESHOLD_S:
                classification = "early" if offset < 0 else "late"
                tags = [classification, "timing_error"]
            else:
                classification, tags = "correct", ["correct"]
                correct += 1
            hold = None if distance else hold_tag(ref, stu)
            if hold:
                tags = [*tags, hold]
        errors.append({"position": position, "reference_index": pair.reference_index, "student_index": pair.played_index,
                       "ref_note": ref.get("note") if ref else None, "stu_note": stu.get("note") if stu else None,
                       "classification": classification, "tags": tags})
    total = len(reference_notes)
    accuracy = max(0.0, correct / total - (0.25 * extras / total)) if total else (1.0 if not student_notes else 0.0)
    return SegmentScore(segment_id, accuracy, _timing_expressiveness(aligned_pairs), errors)


def build_session_summary(segment_scores: List[SegmentScore]) -> Dict[str, Any]:
    if not segment_scores:
        return {"overall_accuracy": 0.0, "overall_expressiveness": None, "segments_scored": 0}
    expressiveness = [s.expressiveness_score for s in segment_scores if s.expressiveness_score is not None]
    return {"overall_accuracy": round(statistics.mean(s.accuracy_score for s in segment_scores), 4),
            "overall_expressiveness": round(statistics.mean(expressiveness), 3) if expressiveness else None,
            "segments_scored": len(segment_scores)}
