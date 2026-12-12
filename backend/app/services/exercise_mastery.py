import re


PITCH_NAMES = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")


def pitch_name(midi: int | None) -> str | None:
    return f"{PITCH_NAMES[midi % 12]}{midi // 12 - 1}" if midi is not None and 0 <= midi <= 127 else None


def note_name_to_midi(note: str) -> int | None:
    pitch_classes = {"C": 0, "C#": 1, "DB": 1, "D": 2, "D#": 3, "EB": 3, "E": 4,
                     "F": 5, "F#": 6, "GB": 6, "G": 7, "G#": 8, "AB": 8, "A": 9, "A#": 10, "BB": 10, "B": 11}
    match = re.fullmatch(r"([A-G](?:#|B)?)(-?\d+)", note.upper())
    if not match or match.group(1) not in pitch_classes:
        return None
    return (int(match.group(2)) + 1) * 12 + pitch_classes[match.group(1)]


def skill_key_for(exercise_type: str, concept: dict) -> str:
    if exercise_type == "ear_identify":
        options = [str(note) for note in concept.get("options", [])]
        correct = str(concept.get("correct_note", ""))
        other = next((note for note in options if note != correct), "unknown")
        return f"ear_identify:{correct}_vs_{other}"
    return f"{exercise_type}:{concept.get('target_note') or concept.get('target_midi') or concept.get('concept', 'general')}"
