"""Run explicitly against a migrated, seeded, disposable loopback PostgreSQL database."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import event, text

from app.api.course import LessonCompleteIn, complete_course_lesson
from app.core.database import SessionLocal
from app.models.course_lesson import CourseLessonAttempt, CourseLessonProgress, CourseLessonRun, CourseSongTake
from app.models.curriculum import CurriculumLesson
from app.models.user import User
from app.models.user_gamification import UserGamification
from app.tests.unit.course_song_fixture import standard_take


def check(db, changed):
    def student():
        return User(email=f"{uuid4()}@example.com", full_name="Concurrency test", role="STUDENT")

    user, other = student(), student()
    db.add_all([user, other])
    db.flush()
    drills = db.query(CurriculumLesson).filter_by(slug="s1-u1-drills").one()
    song = db.query(CurriculumLesson).filter_by(slug="s1-u1-song").one()
    db.add(CourseLessonProgress(user_id=user.id, lesson_id=drills.id, status="completed", best_score=950))
    db.commit()
    uid = user.id
    take = standard_take(db, user, song)
    payload = LessonCompleteIn(performance=take)
    for who, slug, body, code in [(other, song.slug, payload, 404), (user, "s1-u2-song", payload, 404),
                                  (user, song.slug, LessonCompleteIn(score=1000), 422)]:
        try:
            complete_course_lesson(slug, body, db, who)
        except HTTPException as exc:
            assert exc.status_code == code
            db.rollback()
        else:
            raise AssertionError("Invalid submission accepted")

    def fail_commit(session):
        session.flush()
        raise RuntimeError("abort after flush")

    event.listen(db, "before_commit", fail_commit, once=True)
    try:
        complete_course_lesson(song.slug, payload, db, user)
    except RuntimeError as exc:
        assert str(exc) == "abort after flush"
        db.rollback()
    else:
        raise AssertionError("Fault injection did not run")
    receipt = db.get(CourseSongTake, take.take_id)
    assert receipt.result is None and receipt.evidence is None
    for model in (CourseLessonRun, CourseLessonAttempt, UserGamification):
        assert not db.query(model).filter_by(user_id=uid).count()
    assert db.query(CourseLessonProgress).filter_by(user_id=uid).count() == 1
    db.rollback()

    barrier = Barrier(2, timeout=15)

    def finish(wrong):
        with SessionLocal() as connection:
            pid = connection.scalar(text("select pg_backend_pid()"))
            learner = connection.get(User, uid)
            data = payload.model_copy(deep=True)
            if wrong:
                data.performance.presses[0].pitch = 65
            barrier.wait()
            try:
                result = complete_course_lesson("s1-u1-song", data, connection, learner)
                return pid, 200, result
            except HTTPException as exc:
                return pid, exc.status_code, None

    with ThreadPoolExecutor(2) as pool:
        a, b = pool.map(finish, [False, changed])
    assert a[0] != b[0]
    assert sorted([a[1], b[1]]) == [200, 409 if changed else 200]
    result = a[2] or b[2]
    if not changed:
        assert a[2] == b[2] and result["score"] == 1000
    run = db.query(CourseLessonRun).filter_by(user_id=uid).one()
    assert run.id == take.take_id and run.score == result["score"]
    assert db.get(CourseSongTake, run.id).result == result
    assert db.query(CourseLessonAttempt).filter_by(user_id=uid).count() == 17
    assert db.get(UserGamification, uid).xp == result["xp_awarded"] == 35
    assert db.query(CourseLessonProgress).filter_by(user_id=uid, lesson_id=song.id).one().attempts == 1
    print("Changed" if changed else "Identical", a[1], b[1], run.score, "one run, 35 XP")


if __name__ == "__main__":
    with SessionLocal() as session:
        url = session.bind.url
        if url.host != "127.0.0.1" or url.database != "mx_course_test" or url.get_backend_name() != "postgresql":
            raise SystemExit("Requires the disposable local mx_course_test database")
        for changed in (False, True):
            check(session, changed)
