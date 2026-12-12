from collections import defaultdict


def skill_key_for(exercise_type: str, concept: dict) -> str:
    if exercise_type == "ear_identify":
        options = [str(note) for note in concept.get("options", [])]
        correct = str(concept.get("correct_note", ""))
        other = next((note for note in options if note != correct), "unknown")
        return f"ear_identify:{correct}_vs_{other}"
    return f"{exercise_type}:{concept.get('target_note') or concept.get('target_midi') or concept.get('concept', 'general')}"


def accuracy_for(attempts) -> float:
    recent = list(attempts)[-20:]
    return sum(bool(attempt.correct) for attempt in recent) / len(recent) if recent else 0.0


def recommended_reviews(groups):
    return [
        {**item, "accuracy": accuracy_for(item["attempts"]), "attempt_count": min(20, len(item["attempts"]))}
        for item in groups if item["attempts"] and accuracy_for(item["attempts"]) < 0.7
    ]
