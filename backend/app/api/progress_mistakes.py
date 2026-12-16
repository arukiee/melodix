from collections import Counter, defaultdict
from datetime import datetime, timezone
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import get_current_active_student
from app.core.database import get_db
from app.core.mastery_config import SKILL_MIN_ANSWERS
from app.models.course_lesson import CourseLessonAttempt
from app.models.practice_note_result import PracticeNoteResult
from app.models.song import Song
from app.models.user import User
from app.services.exercise_mastery import note_name_to_midi, pitch_name
from app.services.song_patterns import song_mistake_patterns
from app.services.student_summary import skill_mastery, weak_notes

router = APIRouter(prefix="/progress", tags=["progress"])


@router.get("/mistakes")
def progress_mistakes(db: Session = Depends(get_db), current_user: User = Depends(get_current_active_student),
                      song_id: Optional[UUID] = None):
    if song_id is None:
        return note_mistakes(db, current_user.id)
    song = db.query(Song).filter(Song.id == song_id).first()
    if not song or not (song.is_public or song.created_by == current_user.id):
        raise HTTPException(status_code=404, detail="Song not found")
    return song_mistake_patterns(db, current_user.id, song.id, datetime.now(timezone.utc))


def note_mistakes(db: Session, user_id):
    """Review-due notes plus historical accuracy, confusions and session trends."""
    totals: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    confusions: Counter[tuple[str, str]] = Counter()
    lesson_attempts = db.query(CourseLessonAttempt).filter_by(user_id=user_id).order_by(CourseLessonAttempt.created_at.asc()).all()
    recent_sessions: list[dict] = []
    for attempt in lesson_attempts:
        target = attempt.target_note.upper()
        totals[target][0] += 1
        totals[target][1] += int(attempt.correct)
        # Song rows store early/late/missed in played_note; only a real wrong key is a confusion.
        if not attempt.correct and attempt.played_note and note_name_to_midi(attempt.played_note) is not None:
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
    skills = skill_mastery(db, user_id, datetime.now(timezone.utc))
    ranked = []
    for note in weak_notes(skills):
        skill = skills[note]
        count, accuracy = skill["answer_count"], skill["accuracy"]
        ranked.append({"note": note, "attempts": count, "correct": round(count * accuracy),
                       "accuracy": accuracy, "strength": skill["strength"]})
    return {"weakest_notes": ranked, "notes": notes,
            "confusions": [{"target": a, "played": b, "count": count} for (a, b), count in confusions.most_common(10)],
            "recent_sessions": recent_sessions, "minimum_attempts": SKILL_MIN_ANSWERS}
