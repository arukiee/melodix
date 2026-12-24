"""Pure sequence alignment for played and reference note events."""
from dataclasses import dataclass
from .score_constants import TIMING_ERROR_THRESHOLD_S
from typing import Any, Dict, List, Optional


@dataclass(frozen=True)
class AlignedNote:
    reference_index: Optional[int]
    played_index: Optional[int]


def _pitch(note: Dict[str, Any]) -> str:
    return str(note.get("note", "")).upper()


def midi_number(event: Dict[str, Any]) -> Optional[int]:
    import re
    names = {"C": 0, "C#": 1, "DB": 1, "D": 2, "D#": 3, "EB": 3, "E": 4,
             "F": 5, "F#": 6, "GB": 6, "G": 7, "G#": 8, "AB": 8, "A": 9, "A#": 10,
             "BB": 10, "B": 11}
    match = re.fullmatch(r"([A-G](?:#|B)?)(-?\d+)", _pitch(event))
    if not match or match.group(1) not in names:
        return None
    return (int(match.group(2)) + 1) * 12 + names[match.group(1)]


def _pitch_distance(left: Dict[str, Any], right: Dict[str, Any]) -> int:
    """Return semitone distance for conventional note names; unknown names compare literally."""
    a, b = midi_number(left), midi_number(right)
    return abs(a - b) if a is not None and b is not None else (0 if _pitch(left) == _pitch(right) else 12)


def align_notes(played: List[Dict[str, Any]], reference: List[Dict[str, Any]], gap_cost: float = 1.0, *, exact_pitch: bool = False) -> List[AlignedNote]:
    """Needleman–Wunsch alignment; timing is intentionally excluded from cost."""
    rows, cols = len(reference), len(played)
    # Within a chord, key-down order is arbitrary. Keep the original indices for feedback.
    order = list(range(cols))
    for i in range(rows):
        onset = reference[i].get("onset")
        if onset is None or i and reference[i - 1].get("onset") == onset:
            continue
        end = i + 1
        while end < rows and reference[end].get("onset") == onset:
            end += 1
        if end == i + 1:
            continue
        rank = {_pitch(reference[k]): k for k in range(i, end)}
        positions = [j for j in range(cols) if _pitch(played[j]) in rank and abs(played[j].get("onset", 0) - onset) <= TIMING_ERROR_THRESHOLD_S]
        if positions and played[positions[-1]].get("onset", 0) - played[positions[0]].get("onset", 0) <= TIMING_ERROR_THRESHOLD_S:
            for j, original in zip(positions, sorted(positions, key=lambda n: rank.get(_pitch(played[n]), end))):
                order[j] = original
    costs = [[0.0] * (cols + 1) for _ in range(rows + 1)]
    # Course uses onset proximity only to break equal-cost pitch paths.
    proximity = [[0.0] * (cols + 1) for _ in range(rows + 1)] if exact_pitch else None
    back = [[""] * (cols + 1) for _ in range(rows + 1)]
    for i in range(1, rows + 1):
        costs[i][0], back[i][0] = i * gap_cost, "missed"
    for j in range(1, cols + 1):
        costs[0][j], back[0][j] = j * gap_cost, "extra"
    for i in range(1, rows + 1):
        for j in range(1, cols + 1):
            ref, key = reference[i - 1], played[order[j - 1]]
            substitution = float(_pitch(ref) != _pitch(key)) if exact_pitch else min(2.0, _pitch_distance(ref, key) / 6.0)
            choices = ((costs[i - 1][j - 1] + substitution, "pair"),
                       (costs[i - 1][j] + gap_cost, "missed"),
                       (costs[i][j - 1] + gap_cost, "extra"))
            if proximity is None:
                costs[i][j], back[i][j] = min(choices, key=lambda item: item[0])
            else:
                offsets = (proximity[i-1][j-1] + abs(ref["onset"] - key["onset"]),
                           proximity[i-1][j], proximity[i][j-1])
                best = min(range(3), key=lambda k: (choices[k][0], offsets[k]))
                costs[i][j], back[i][j] = choices[best]
                proximity[i][j] = offsets[best]
    result: List[AlignedNote] = []
    i, j = rows, cols
    while i or j:
        action = back[i][j]
        # If the same pitch occurs twice and only one was played, break the edit tie by proximity.
        if (not exact_pitch and i >= 2 and j and costs[i][j] == costs[i - 1][j] + gap_cost
                and _pitch(reference[i - 2]) == _pitch(reference[i - 1]) == _pitch(played[order[j - 1]])
                and played[order[j - 1]].get("onset", 0) < (reference[i - 2].get("onset", 0) + reference[i - 1].get("onset", 0)) / 2):
            action = "missed"
        if action == "pair":
            result.append(AlignedNote(i - 1, order[j - 1])); i -= 1; j -= 1
        elif action == "missed":
            result.append(AlignedNote(i - 1, None)); i -= 1
        else:
            result.append(AlignedNote(None, order[j - 1])); j -= 1
    return list(reversed(result))
