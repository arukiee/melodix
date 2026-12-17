from __future__ import annotations

import random
from datetime import datetime, timezone
from typing import Any

from sqlalchemy.orm import Session

from app.models.course_learning import CourseAttempt, CourseConfusionPair, CourseLearnerItem
from app.db.course_pilot import PILOT_ID
from app.models.curriculum import CurriculumExercise


def generate_targeted_practice(
    db: Session,
    *,
    user_id,
    seed: int = 0,
    limit: int = 10,
) -> list[dict[str, Any]]:
    limit = max(8, min(15, limit))
    learners = db.query(CourseLearnerItem).filter(CourseLearnerItem.user_id == user_id).all()
    attempts = db.query(CourseAttempt).filter(CourseAttempt.user_id == user_id).all()
    confusions = db.query(CourseConfusionPair).filter(CourseConfusionPair.user_id == user_id).all()
    exercises = db.query(CurriculumExercise).filter(CurriculumExercise.lesson_id != PILOT_ID).all()  # never the pilot's cards
    if not exercises:
        return []

    weak_keys = {
        item.item_key.upper()
        for item in learners
        if item.mastery < 0.8
    }
    recent_error_keys = {
        attempt.item_key.upper()
        for attempt in attempts
        if not attempt.is_correct
    }
    weak_keys |= recent_error_keys
    due_keys = {
        item.item_key.upper()
        for item in learners
        if _is_due(item.due_at) and item.item_key.upper() not in weak_keys
    }
    strong_keys = {
        item.item_key.upper()
        for item in learners
        if item.mastery >= 0.8 and item.item_key.upper() not in weak_keys | due_keys
    }

    confusion_keys = {pair.expected_item.upper() for pair in confusions}
    weak_keys |= confusion_keys
    error_counts = {
        "identify": sum(attempt.error_type == "identified_wrong" for attempt in attempts),
        "find": sum(attempt.error_type == "played_wrong_key" for attempt in attempts),
    }
    preferred_type = "listen_and_identify" if error_counts["identify"] > error_counts["find"] else "find_and_play"

    by_key: dict[str, list[CurriculumExercise]] = {}
    for exercise in exercises:
        concept = (exercise.content or {}).get("concept") or {}
        key = str(concept.get("pitch_class") or concept.get("note") or "").upper()
        by_key.setdefault(key, []).append(exercise)

    rng = random.Random(seed)
    for values in by_key.values():
        rng.shuffle(values)

    def take(keys: set[str], count: int, reason: str) -> list[dict[str, Any]]:
        result = []
        for key in sorted(keys):
            for exercise in by_key.get(key, []):
                result.append(_drill(exercise, reason, preferred_type if key in confusion_keys else None))
        rng.shuffle(result)
        return result[:count]

    weak_count = round(limit * 0.6)
    due_count = round(limit * 0.2)
    strong_count = limit - weak_count - due_count
    result = take(weak_keys, weak_count, "Weak or recent error")
    result += take(due_keys, due_count, "Due for review")
    result += take(strong_keys, strong_count, "Keep strong")

    if len(result) < 8:
        fallback = [
            _drill(exercise, "Start with the current lesson", None)
            for exercise in sorted(exercises, key=lambda item: str(item.id))
        ]
        existing = {item["exercise_id"] for item in result}
        result.extend(item for item in fallback if item["exercise_id"] not in existing)
    return result[:limit]


def _drill(exercise: CurriculumExercise, reason: str, preferred_type: str | None) -> dict[str, Any]:
    stages = (exercise.content or {}).get("stages") or []
    stage_types = {str(stage.get("type")) for stage in stages}
    drill_type = preferred_type
    if drill_type is None:
        drill_type = "listen_and_identify" if "listen_and_identify" in stage_types else (
            "find_and_play" if "find_and_play" in stage_types else "listen_and_play"
        )
    return {
        "exercise_id": str(exercise.id),
        "title": exercise.title,
        "exercise_type": drill_type,
        "reason": reason,
    }


def _is_due(value: datetime) -> bool:
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value <= datetime.now(timezone.utc)
