from collections import Counter, defaultdict
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_active_student
from app.core.database import get_db
from app.models.course_lesson import CourseLessonAttempt
from app.models.practice_note_result import PracticeNoteResult
from app.models.user import User

router = APIRouter(prefix="/progress", tags=["progress"])
PITCH_NAMES = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")


def pitch_name(midi: int | None) -> str | None:
    return f"{PITCH_NAMES[midi % 12]}{midi // 12 - 1}" if midi is not None and 0 <= midi <= 127 else None


@router.get("/mistakes")
def progress_mistakes(db: Session = Depends(get_db), current_user: User = Depends(get_current_active_student)):
    return note_mistakes(db, current_user.id)


def note_mistakes(db: Session, user_id):
    """Per-note accuracy and confusions; shared by the student's mistakes view and the teacher's struggling flag."""
    totals: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    confusions: Counter[tuple[str, str]] = Counter()
    lesson_attempts = db.query(CourseLessonAttempt).filter_by(user_id=user_id).order_by(CourseLessonAttempt.created_at.asc()).all()
    recent_sessions: list[dict] = []
    for attempt in lesson_attempts:
        target = attempt.target_note.upper()
        totals[target][0] += 1
        totals[target][1] += int(attempt.correct)
        if not attempt.correct and attempt.played_note:
            confusions[(target, attempt.played_note.upper())] += 1
    note_results = db.query(PracticeNoteResult).filter_by(user_id=user_id).order_by(PracticeNoteResult.created_at.asc()).all()
    session_buckets: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    for result in note_results:
        target, played = pitch_name(result.expected_pitch), pitch_name(result.played_pitch)
        if not target:
            continue
        totals[target][0] += 1
        totals[target][1] += int(result.result_type == "correct")
        if result.result_type != "correct" and played:
            confusions[(target, played)] += 1
        if result.practice_session_id:
            session_key = str(result.practice_session_id)
            session_buckets[session_key][0] += 1
            session_buckets[session_key][1] += int(result.result_type == "correct")
    for session_id, values in list(session_buckets.items())[-10:]:
        recent_sessions.append({"session_id": session_id, "attempts": values[0], "accuracy": values[1] / values[0] if values[0] else 0})
    notes = [{"note": note, "attempts": values[0], "correct": values[1], "accuracy": values[1] / values[0]}
             for note, values in totals.items()]
    ranked = sorted((item for item in notes if item["attempts"] >= 3), key=lambda item: (item["accuracy"], -item["attempts"]))
    return {"weakest_notes": ranked, "notes": notes,
            "confusions": [{"target": a, "played": b, "count": count} for (a, b), count in confusions.most_common(10)],
            "recent_sessions": recent_sessions, "minimum_attempts": 3}
