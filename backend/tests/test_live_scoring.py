from fastapi.testclient import TestClient

from app.core.database import SessionLocal
from app.core.security import create_access_token
from app.factory import create_app
from app.models.practice_note_result import PracticeNoteResult
from app.models.course_learning import CourseAttempt
from app.models.curriculum import (
    CurriculumExercise,
    CurriculumLesson,
    CurriculumModule,
    CurriculumUnit,
    LearningPath,
)
from app.models.practice_session import PracticeSession
from app.models.song import Song
from app.models.user import User


client = TestClient(create_app())


def auth(email: str) -> dict[str, str]:
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == email).one()
        return {"Authorization": f"Bearer {create_access_token(str(user.id), user.role)}"}
    finally:
        db.close()


def test_student_can_save_owned_per_note_results():
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == "student1@melodix.app").one()
        song = db.query(Song).first()
        session = PracticeSession(
            user_id=user.id,
            song_id=song.id,
            phase=1,
            accuracy=80,
            duration_seconds=10,
        )
        db.add(session)
        db.commit()
        db.refresh(session)
        session_id = str(session.id)
    finally:
        db.close()

    response = client.post(
        f"/api/v1/practice/sessions/{session_id}/note-results",
        headers=auth("student1@melodix.app"),
        json=[
            {
                "expected_pitch": 60,
                "played_pitch": 60,
                "result_type": "correct",
                "timing_offset_ms": 24,
            },
            {
                "expected_pitch": 64,
                "played_pitch": None,
                "result_type": "missed",
                "timing_offset_ms": None,
            },
        ],
    )
    assert response.status_code == 201
    assert response.json() == {"saved": 2}

    db = SessionLocal()
    try:
        results = db.query(PracticeNoteResult).filter(
            PracticeNoteResult.practice_session_id == session.id
        ).all()
        assert [(result.expected_pitch, result.result_type) for result in results] == [
            (60, "correct"),
            (64, "missed"),
        ]
    finally:
        db.close()


def test_student_can_save_note_results_for_owned_course_attempt():
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == "student1@melodix.app").one()
        path = LearningPath(title="Test path", slug="test-path")
        module = CurriculumModule(title="Test module", slug="test-module", path=path)
        unit = CurriculumUnit(title="Test unit", slug="test-unit", module=module)
        lesson = CurriculumLesson(title="Test lesson", slug="test-lesson", unit=unit)
        exercise = CurriculumExercise(
            title="Test exercise",
            lesson=lesson,
            exercise_type="PRACTICE",
            content={"concept": {"note": "C4"}},
        )
        db.add(exercise)
        db.flush()
        attempt = CourseAttempt(
            user_id=user.id,
            lesson_id=lesson.id,
            exercise_id=exercise.id,
            item_key="C4",
            exercise_type="listen_and_play",
            input_source="on_screen",
            expected_answer="C4",
            actual_notes=[],
            is_correct=True,
        )
        db.add(attempt)
        db.commit()
        db.refresh(attempt)
        attempt_id = str(attempt.id)
    finally:
        db.close()

    response = client.post(
        f"/api/v1/course/attempts/{attempt_id}/note-results",
        headers=auth("student1@melodix.app"),
        json=[{
            "expected_pitch": 60,
            "played_pitch": 60,
            "result_type": "correct",
            "timing_offset_ms": 12,
        }],
    )
    assert response.status_code == 201
    assert response.json() == {"saved": 1}
