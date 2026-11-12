from fastapi.testclient import TestClient

from app.core.database import SessionLocal
from app.core.security import create_access_token
from app.factory import create_app
from app.models.practice_note_result import PracticeNoteResult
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
