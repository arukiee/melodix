from app.tests.unit.course_song_fixture import add_test_song, standard_take
from app.api.course import (CourseAttemptIn, LessonAttemptIn, LessonCompleteIn, complete_course_lesson,
                            log_lesson_attempt, submit_course_attempt)
from app.models.course_lesson import CourseLessonAttempt, CourseLessonProgress, CourseLessonRun
from app.models.curriculum import CurriculumExercise, CurriculumLesson
from app.tests.unit.test_course_lesson import setup_course


def _song_lesson(db):
    lesson = db.query(CurriculumLesson).filter_by(slug="hear-c").one()
    lesson.lesson_type = "song"
    add_test_song(lesson)
    db.commit()
    return lesson


def test_each_completion_is_its_own_run_and_best_score_is_unchanged():
    db, user = setup_course()
    lesson = _song_lesson(db)
    def play(count):
        perf = standard_take(db, user, lesson)
        perf.presses = perf.presses[:count]
        return complete_course_lesson("hear-c", LessonCompleteIn(performance=perf, duration_seconds=95), db, user)

    first, second = play(18), play(8)

    runs = db.query(CourseLessonRun).filter_by(user_id=user.id, lesson_id=lesson.id).order_by(CourseLessonRun.created_at).all()
    assert [(run.score, run.duration_seconds) for run in runs] == [(900, 20), (400, 20)]
    assert runs[0].stars == first["stars"] and runs[1].stars < runs[0].stars  # each run keeps its own stars
    progress = db.query(CourseLessonProgress).filter_by(user_id=user.id, lesson_id=lesson.id).one()
    assert progress.best_score == 900 and progress.attempts == 2 and progress.stars == first["stars"]
    assert second["best_score"] == 900
    db.close()


def test_no_runs_before_any_completion():
    db, user = setup_course()
    assert db.query(CourseLessonRun).count() == 0
    db.close()


def test_response_time_is_saved_and_missing_time_stays_null():
    db, user = setup_course()
    log_lesson_attempt("hear-c", LessonAttemptIn(step="find", played_note="C4", response_time_ms=1840), db, user)
    log_lesson_attempt("hear-c", LessonAttemptIn(step="find", played_note="D4"), db, user)  # older client: no time
    assert [row.response_time_ms for row in db.query(CourseLessonAttempt).order_by(CourseLessonAttempt.created_at)] == [1840, None]

    exercise = db.query(CurriculumExercise).filter_by(title="C practice").one()
    exercise.exercise_type = "locate_note"
    exercise.content = {"concept": {"target_note": "C4", "target_midi": 60}}
    db.commit()
    submit_course_attempt(CourseAttemptIn(exercise_id=exercise.id, answer_given="60", input_source="on_screen",
                                          response_time_ms=2300), db, user)
    assert db.query(CourseLessonAttempt).filter_by(step="locate_note").one().response_time_ms == 2300
    db.close()
