from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy.orm import Session
from sqlalchemy import func

from app.models.course_learning import CourseAttempt, CourseConfusionPair, CourseLearnerItem


ERROR_TYPES = {
    "wrong_note",
    "octave_error",
    "adjacent_key",
    "random_note",
    "slow_correct",
    "hint_dependent",
    "identified_wrong",
    "played_wrong_key",
}


@dataclass(frozen=True)
class EvaluatedAttempt:
    is_correct: bool
    error_type: Optional[str]


def evaluate_course_attempt(
    *,
    expected_identity: str,
    expected_note: str,
    answer_given: Optional[str],
    notes_played: list[dict],
    response_time_ms: Optional[int],
    baseline_ms: Optional[int],
    hints_used: int,
) -> EvaluatedAttempt:
    identity_correct = answer_given is None or answer_given.strip().upper() == expected_identity.upper()
    played_notes = {
        str(note.get("note", "")).strip().upper()
        for note in notes_played
        if isinstance(note, dict)
    }
    played_correct = not notes_played or expected_note.upper() in played_notes
    if answer_given is not None and not identity_correct:
        return EvaluatedAttempt(False, "identified_wrong")
    if notes_played and not played_correct:
        return EvaluatedAttempt(False, "played_wrong_key")
    if hints_used:
        return EvaluatedAttempt(True, "hint_dependent")
    if baseline_ms and response_time_ms and response_time_ms > baseline_ms * 1.5:
        return EvaluatedAttempt(True, "slow_correct")
    return EvaluatedAttempt(True, None)


def _note_parts(note: str) -> tuple[str, int] | None:
    if not note:
        return None
    pitch = note[:-1]
    try:
        return pitch, int(note[-1])
    except ValueError:
        return None


def classify_attempt(
    expected: str,
    given: Optional[str],
    response_time_ms: Optional[int],
    baseline_ms: Optional[int],
    hints_used: int,
) -> EvaluatedAttempt:
    if given == expected:
        if hints_used:
            return EvaluatedAttempt(True, "hint_dependent")
        if baseline_ms and response_time_ms and response_time_ms > baseline_ms * 1.5:
            return EvaluatedAttempt(True, "slow_correct")
        return EvaluatedAttempt(True, None)
    if not given:
        return EvaluatedAttempt(False, "wrong_note")

    expected_parts = _note_parts(expected)
    given_parts = _note_parts(given)
    if expected_parts and given_parts:
        expected_pitch, expected_octave = expected_parts
        given_pitch, given_octave = given_parts
        if expected_pitch == given_pitch and expected_octave != given_octave:
            return EvaluatedAttempt(False, "octave_error")
        if expected_octave == given_octave:
            pitch_order = {
                "C": 0, "C#": 1, "D": 2, "D#": 3, "E": 4,
                "F": 5, "F#": 6, "G": 7, "G#": 8, "A": 9,
                "A#": 10, "B": 11,
            }
            if expected_pitch in pitch_order and given_pitch in pitch_order:
                distance = abs(pitch_order[expected_pitch] - pitch_order[given_pitch])
                if distance <= 2:
                    return EvaluatedAttempt(False, "adjacent_key")
    return EvaluatedAttempt(False, "random_note")


def _next_due(box: int, now: datetime) -> datetime:
    return now + timedelta(days=(1, 3, 7, 14, 30)[min(box - 1, 4)])


def record_attempt(
    db: Session,
    *,
    user_id,
    lesson_id,
    exercise_id,
    item_key: str,
    category: str,
    exercise_type: str,
    input_source: str,
    expected_answer: str,
    given_answer: Optional[str],
    actual_notes: list[dict],
    response_time_ms: Optional[int],
    hints_used: int,
    replays_used: int,
    evaluated: Optional[EvaluatedAttempt] = None,
) -> CourseAttempt:
    now = datetime.now(timezone.utc)
    learner = db.query(CourseLearnerItem).filter(
        CourseLearnerItem.user_id == user_id,
        CourseLearnerItem.item_key == item_key,
    ).first()
    baseline = None
    if learner and learner.correct_count:
        baseline = db.query(func.avg(CourseAttempt.response_time_ms)).filter(
            CourseAttempt.user_id == user_id,
            CourseAttempt.item_key == item_key,
            CourseAttempt.is_correct.is_(True),
            CourseAttempt.response_time_ms.is_not(None),
        ).scalar()
        baseline = int(baseline) if baseline else None
    evaluated = evaluated or classify_attempt(
        expected_answer, given_answer, response_time_ms, baseline, hints_used
    )

    if learner is None:
        learner = CourseLearnerItem(
            user_id=user_id,
            item_key=item_key,
            category=category,
            due_at=now,
            mastery=0.0,
            box=1,
            correct_count=0,
            incorrect_count=0,
            slow_count=0,
            hint_count=0,
        )
        db.add(learner)
    if evaluated.is_correct:
        learner.correct_count += 1
        learner.box = min(5, learner.box + 1)
    else:
        learner.incorrect_count += 1
        learner.box = max(1, learner.box - 1)
        if given_answer:
            pair = db.query(CourseConfusionPair).filter(
                CourseConfusionPair.user_id == user_id,
                CourseConfusionPair.expected_item == expected_answer,
                CourseConfusionPair.answered_item == given_answer,
            ).first()
            if pair is None:
                pair = CourseConfusionPair(
                    user_id=user_id,
                    expected_item=expected_answer,
                    answered_item=given_answer,
                    count=0,
                    last_seen_at=now,
                )
                db.add(pair)
            pair.count += 1
            pair.last_seen_at = now
    if evaluated.error_type == "slow_correct":
        learner.slow_count += 1
    if hints_used:
        learner.hint_count += hints_used
    learner.mastery = round(min(1.0, learner.box / 5), 3)
    learner.due_at = _next_due(learner.box, now)
    learner.last_attempt_at = now

    attempt = CourseAttempt(
        user_id=user_id,
        lesson_id=lesson_id,
        exercise_id=exercise_id,
        item_key=item_key,
        exercise_type=exercise_type,
        input_source=input_source,
        expected_answer=expected_answer,
        given_answer=given_answer,
        actual_notes=actual_notes,
        is_correct=evaluated.is_correct,
        response_time_ms=response_time_ms,
        hints_used=hints_used,
        replays_used=replays_used,
        error_type=evaluated.error_type,
    )
    db.add(attempt)
    db.commit()
    db.refresh(attempt)
    return attempt
