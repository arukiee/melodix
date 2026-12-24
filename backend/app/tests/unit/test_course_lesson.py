from app.tests.unit.course_song_fixture import add_test_song, standard_take
from datetime import datetime, timezone

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.api.course import (complete_course_lesson, get_course, get_course_lesson, get_gamification, log_lesson_attempt,
                            recommended_review, select_course_path, start_placement, submit_course_attempt,
                            CourseAttemptIn, LessonAttemptIn, LessonCompleteIn)
from app.api.teacher import _next_course_lesson
from app.core.database import Base
from app.db.seed_section_one import seed_section_one
from app.models.curriculum import CurriculumExercise, CurriculumLesson, CurriculumModule, CurriculumUnit, LearningPath
from app.models.course_lesson import CourseLessonRun, CourseLessonAttempt, CourseLessonProgress
from app.models.user_gamification import UserGamification
from app.models.user_exercise_attempt import UserExerciseAttempt
from app.models.user import User


def setup_course():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
    user = User(email="student@example.com", full_name="Student", role="STUDENT")
    path = LearningPath(title="Ear course", slug="ear-first-piano-foundations")
    module = CurriculumModule(title="Unit", slug="unit", path=path)
    unit = CurriculumUnit(title="Middle C", slug="middle-c", module=module)
    first = CurriculumLesson(title="Hear C", slug="hear-c", unit=unit, display_order=1)
    second = CurriculumLesson(title="Hear D", slug="hear-d", unit=unit, display_order=2)
    CurriculumExercise(title="C practice", lesson=first, content={"concept": {"note": "C4", "pitch_class": "C"}})
    CurriculumExercise(title="D practice", lesson=second, content={"concept": {"note": "D4", "pitch_class": "D"}})
    db.add_all([user, path, module, unit, first, second])
    db.commit()
    return db, user


def test_path_selection_keeps_section_one_priority_and_published_ear_fallback():
    db, user = setup_course()
    seed_section_one(db)
    for version, first in [("legacy", "s1-u1-drills"), ("ear-first", "hear-c")]:
        selected = select_course_path(db, user.id)
        assert selected.version == version
        assert selected.student_id == user.id
        course = get_course(db, user)
        assert course["continue_target"]["href"] == f"/course/lessons/{first}"
        assert _next_course_lesson(db, user.id)["slug"] == first
        assert get_course_lesson(first, db, user)["id"] == str(selected.lessons[0].id)
        assert course["placement_available"] == (version == "legacy")
        if version == "ear-first":
            with pytest.raises(HTTPException) as closed:
                start_placement(db, user)
            assert closed.value.status_code == 409
        selected.path.is_published = False
        db.commit()

    with pytest.raises(HTTPException) as missing:
        get_course(db, user)
    assert missing.value.status_code == 404
    assert _next_course_lesson(db, user.id) is None
    db.close()


def test_incorrect_answer_does_not_reduce_xp_and_a_run_under_600_keeps_next_locked():
    db, user = setup_course()
    db.add(UserGamification(user_id=user.id, xp=15, streak_days=1))
    db.commit()
    course = get_course(db, user)
    lessons = course["modules"][0]["units"][0]["lessons"]
    assert [lesson["status"] for lesson in lessons] == ["available", "locked"]

    with pytest.raises(HTTPException) as locked:
        get_course_lesson("hear-d", db, user)
    assert locked.value.status_code == 403

    result = log_lesson_attempt("hear-c", LessonAttemptIn(step="find", played_note="D4"), db, user)
    assert result == {"correct": False, "target_note": "C4"}
    attempt = db.query(CourseLessonAttempt).one()
    assert attempt.step == "find" and attempt.played_note == "D4" and not attempt.correct
    assert db.query(UserGamification).one().xp == 15

    failed = complete_course_lesson("hear-c", LessonCompleteIn(), db, user)
    assert failed["passed"] is False and failed["score"] == 0 and failed["xp_awarded"] == 0
    assert db.query(UserGamification).one().xp == 15
    assert db.query(CourseLessonRun).count() == 1
    assert [lesson["status"] for lesson in get_course(db, user)["modules"][0]["units"][0]["lessons"]] == ["available", "locked"]

    for _ in range(2):
        log_lesson_attempt("hear-c", LessonAttemptIn(step="find", played_note="C4"), db, user)
    completion = complete_course_lesson("hear-c", LessonCompleteIn(), db, user)
    assert completion["passed"] is True and completion["xp_awarded"] > 0
    assert db.query(UserGamification).one().xp == 15 + completion["xp_awarded"]
    lessons = get_course(db, user)["modules"][0]["units"][0]["lessons"]
    assert [lesson["status"] for lesson in lessons] == ["completed", "available"]
    assert get_course_lesson("hear-d", db, user)["target_note"] == "D4"
    db.close()


def test_ear_identify_wrong_answer_is_recorded_and_recommended_as_advisory_review():
    db, user = setup_course()
    exercise = db.query(CurriculumExercise).filter_by(title="C practice").one()
    exercise.exercise_type = "ear_identify"
    exercise.content = {"concept": {"correct_note": "C4", "options": ["C4", "D4"]}}
    db.commit()
    result = submit_course_attempt(CourseAttemptIn(exercise_id=exercise.id, answer_given="D4",
                                                   input_source="on_screen"), db, user)
    assert result["is_correct"] is False
    row = db.query(UserExerciseAttempt).one()
    assert row.skill_key == "ear_identify:C4_vs_D4" and row.correct is False
    assert recommended_review(db, user) == []
    for _ in range(4):
        submit_course_attempt(CourseAttemptIn(exercise_id=exercise.id, answer_given="D4",
                                              input_source="on_screen"), db, user)
    review = recommended_review(db, user)
    assert review[0]["skill_key"] == "C4"
    assert len(review) == 1 and review[0]["unit_slug"] == "middle-c"
    assert review[0]["accuracy"] == 0
    db.close()


@pytest.mark.parametrize(("lesson_type", "score", "expected_xp", "passed"), [
    ("drill", None, 0, False),
    ("song", 950, 35, True),
])
def test_wrong_answers_never_cost_xp_and_only_a_pass_completes(lesson_type, score, expected_xp, passed):
    db, user = setup_course()
    lesson = db.query(CurriculumLesson).filter_by(slug="hear-c").one()
    lesson.lesson_type = lesson_type
    if lesson_type == "song":
        add_test_song(lesson)
    second_exercise = CurriculumExercise(
        title="Second drill", lesson=lesson, exercise_type="note_match",
        content={"concept": {"target_note": "D4", "target_midi": 62}}, display_order=2,
    )
    db.add(second_exercise)
    db.flush()
    wrong_exercises = [lesson.exercises[0], second_exercise]
    wrong_exercises[0].exercise_type = "locate_note"
    wrong_exercises[0].content = {"concept": {"target_note": "C4", "target_midi": 60}}
    today = datetime.now(timezone.utc).date()
    starting_xp, starting_streak = 40, 6
    db.add(UserGamification(user_id=user.id, xp=starting_xp, streak_days=starting_streak,
                            last_practice_date=today))
    db.commit()

    for exercise, wrong_answer in zip(wrong_exercises, ("D4", "C4")):
        attempt = submit_course_attempt(CourseAttemptIn(
            exercise_id=exercise.id, answer_given=wrong_answer, input_source="on_screen",
        ), db, user)
        assert attempt["is_correct"] is False
        assert "blocked_by_hearts" not in attempt
        assert db.query(UserGamification).one().xp == starting_xp
        assert db.query(UserGamification).one().streak_days == starting_streak

    assert db.query(UserExerciseAttempt).filter_by(user_id=user.id, correct=False).count() == len(wrong_exercises)
    perf = standard_take(db, user, lesson) if lesson.song else None
    if perf:
        perf.presses.pop()
    progress_result = complete_course_lesson("hear-c", LessonCompleteIn(performance=perf), db, user)
    if score is not None:
        assert progress_result["score"] == score
    assert "blocked_by_hearts" not in progress_result and "limited" not in progress_result
    progress = db.query(CourseLessonProgress).filter_by(user_id=user.id, lesson_id=lesson.id).one()
    state = db.query(UserGamification).one()
    assert (progress.status == "completed") is passed and (progress.completed_at is not None) is passed
    assert progress_result["xp_awarded"] == expected_xp
    assert state.xp == starting_xp + expected_xp
    assert state.streak_days == starting_streak
    response = get_gamification(db, user)
    assert not {"hearts", "blocked_by_hearts", "limited"} & response.keys()
    db.close()


def test_hot_cross_buns_shares_one_timeline_and_preserves_progress():
    db, user = setup_course()
    seed_section_one(db)
    lesson = get_course_lesson("s1-u1-drills", db, user)
    intro = lesson["exercises"][0]["payload"]
    assert [a["kind"] for a in intro["activities"]] == ["meet", "match", "ear", "memory", "staff", "rhythm"]
    for exercise in lesson["exercises"]:
        submit_course_attempt(CourseAttemptIn(exercise_id=exercise["id"], answer_given="C4",
                                              input_source="on_screen"), db, user)
    assert complete_course_lesson(lesson["slug"], LessonCompleteIn(), db, user)["passed"]
    seed_section_one(db, only_unit=1)
    assert get_course_lesson(lesson["slug"], db, user)["status"] == "completed"
    song = get_course_lesson("s1-u1-song", db, user)["song"]
    assert song["title"] == "Hot Cross Buns"
    assert song["golden_midi"] == intro["golden_midi"]
    assert intro["phrases"] == [3, 3, 8, 3]
    descending = [64, 62, 60]
    assert [n["midi"] for n in song["golden_midi"]] == descending * 2 + [60] * 4 + [62] * 4 + descending
    elapsed = 0
    for n, beats in zip(song["golden_midi"], [1, 1, 2] * 2 + [0.5] * 8 + [1, 1, 2]):
        assert n["start_ms"] == elapsed
        assert n["duration_ms"] == beats * 750
        elapsed += n["duration_ms"]
    assert elapsed == 12000
    db.close()


def test_mary_repeats_and_skips_share_the_song_timeline():
    db, _ = setup_course()
    seed_section_one(db)
    drills = db.query(CurriculumLesson).filter_by(slug="s1-u2-drills").one()
    song = db.query(CurriculumLesson).filter_by(slug="s1-u2-song").one().song
    original_id = song.id
    seed_section_one(db, only_unit=2)
    plan = drills.exercises[0].content["concept"]
    assert song.id == original_id and song.title == plan["song_title"] == "Mary Had a Little Lamb"
    assert song.bpm == plan["bpm"] == 80
    assert song.golden_midi == plan["golden_midi"]
    assert plan["phrases"] == [4, 3, 3, 3, 4, 4, 5]
    assert sum(plan["phrases"]) == len(song.golden_midi) == 26
    assert {m for a in plan["activities"] for m in a.get("keys", [])} == {60, 62, 64, 67}
    elapsed = 0
    for i, (note, name) in enumerate(zip(song.golden_midi, "EDCDEEEDDDEGGEDCDEEEEDDEDC")):
        assert note["midi"] == {"C": 60, "D": 62, "E": 64, "G": 67}[name]
        assert note["start_ms"] == elapsed
        assert note["duration_ms"] == (3000 if i == 25 else 1500 if i in (6, 9, 12) else 750)
        elapsed += note["duration_ms"]
    assert elapsed == 24000
    db.close()


def test_ode_to_joy_keeps_quarter_note_checks_and_eight_bars():
    db, _ = setup_course()
    seed_section_one(db)
    drills = db.query(CurriculumLesson).filter_by(slug="s1-u3-drills").one()
    song = db.query(CurriculumLesson).filter_by(slug="s1-u3-song").one().song
    ids = [exercise.id for exercise in drills.exercises]
    seed_section_one(db, only_unit=3)
    assert len(ids) == 3 and ids == [exercise.id for exercise in drills.exercises]
    for exercise in drills.exercises:
        concept = exercise.content["concept"]
        assert exercise.exercise_type == "rhythm_tap" and concept["pattern_beats"] == [1, 1, 1]
        assert concept["count_in"] == 4 and concept["bpm"] == exercise.tempo_bpm == song.bpm == 80
    plan = drills.exercises[0].content["concept"]
    assert plan["song_title"] == song.title == "Ode to Joy"
    assert plan["golden_midi"] == song.golden_midi
    assert plan["phrases"] == [4, 4, 4, 3] * 2
    assert sum(plan["phrases"]) == len(song.golden_midi) == 30
    elapsed = 0
    for i, (note, name) in enumerate(zip(song.golden_midi, "EEFGGFEDCCDEEDD" "EEFGGFEDCCDEDCC")):
        assert note["midi"] == {"C": 60, "D": 62, "E": 64, "F": 65, "G": 67}[name]
        assert note["start_ms"] == elapsed
        assert note["duration_ms"] == (1500 if i in (14, 29) else 750)
        elapsed += note["duration_ms"]
    assert elapsed == 24000
    db.close()


def test_twinkle_half_notes_and_six_phrases_share_a_timeline():
    db, _ = setup_course()
    seed_section_one(db)
    drills = db.query(CurriculumLesson).filter_by(slug="s1-u4-drills").one()
    song = db.query(CurriculumLesson).filter_by(slug="s1-u4-song").one().song
    ids = [exercise.id for exercise in drills.exercises]
    seed_section_one(db, only_unit=4)
    assert len(ids) == 4 and ids == [exercise.id for exercise in drills.exercises]
    for exercise in drills.exercises[:3]:
        concept = exercise.content["concept"]
        assert concept["pattern_beats"] == [2, 2, 2] and concept["count_in"] == 4
        assert concept["bpm"] == exercise.tempo_bpm == song.bpm == 80
    ear = drills.exercises[-1].content["concept"]
    assert ear["target_midi"] == 69 and ear["correct_note"] == "A4"
    plan = drills.exercises[0].content["concept"]
    assert plan["song_title"] == song.title == "Twinkle Twinkle Little Star"
    assert plan["golden_midi"] == song.golden_midi
    assert plan["phrases"] == [7] * 6 and len(song.golden_midi) == 42
    for i, phrase in enumerate(["CCGGAAG", "FFEEDDC", "GGFFEED", "GGFFEED", "CCGGAAG", "FFEEDDC"]):
        for j, name in enumerate(phrase):
            note = song.golden_midi[i * 7 + j]
            assert note["midi"] == {"C": 60, "D": 62, "E": 64, "F": 65, "G": 67, "A": 69}[name]
            assert note["start_ms"] == i * 6000 + j * 750
            assert note["duration_ms"] == (1500 if j == 6 else 750)
    db.close()


def test_jingle_bells_requires_unit_four_and_preserves_silence():
    db, user = setup_course()
    seed_section_one(db)
    with pytest.raises(HTTPException) as locked:
        get_course_lesson("s1-u5-drills", db, user)
    assert locked.value.status_code == 403
    previous = db.query(CurriculumLesson).filter_by(slug="s1-u4-song").one()
    db.add(CourseLessonProgress(user_id=user.id, lesson_id=previous.id, status="completed", best_score=900))
    db.commit()
    seed_section_one(db, only_unit=5)
    plan = get_course_lesson("s1-u5-drills", db, user)["exercises"][0]["payload"]
    song = db.query(CurriculumLesson).filter_by(slug="s1-u5-song").one().song
    assert plan["song_title"] == song.title == "Jingle Bells"
    assert plan["bpm"] == song.bpm == 80
    assert plan["golden_midi"] == song.golden_midi
    assert plan["phrases"] == [6, 5, 4, 5, 5]
    assert len(song.golden_midi) == sum(plan["phrases"])
    elapsed = 0
    for i, (note, name) in enumerate(zip(song.golden_midi, "EEEEEE" "EGCDE" "FFFF" "FEEEE" "GGFDC", strict=True)):
        if i == 3:
            elapsed += 750
        assert note["midi"] == {"C": 60, "D": 62, "E": 64, "F": 65, "G": 67}[name]
        assert note["start_ms"] == elapsed
        assert note["duration_ms"] == {5: 1500, 8: 1125, 9: 375, 10: 3000, 18: 375, 19: 375, 24: 3000}.get(i, 750)
        elapsed += note["duration_ms"]
    assert elapsed == 24000
    db.close()


def test_frere_jacques_echoes_preserve_pitch_and_rhythm():
    db, user = setup_course()
    seed_section_one(db)
    with pytest.raises(HTTPException) as locked:
        get_course_lesson("s1-u6-drills", db, user)
    assert locked.value.status_code == 403
    prior = db.query(CurriculumLesson).filter_by(slug="s1-u5-song").one()
    db.add(CourseLessonProgress(user_id=user.id, lesson_id=prior.id, status="completed", best_score=900))
    db.commit()
    drills = get_course_lesson("s1-u6-drills", db, user)
    seed_section_one(db, only_unit=6)
    assert get_course_lesson("s1-u6-drills", db, user) == drills
    lesson = db.query(CurriculumLesson).filter_by(slug="s1-u6-song").one()
    plan = lesson.exercises[0].content["concept"]
    assert lesson.song.title == "Frère Jacques" and lesson.song.bpm == 80
    assert plan["golden_midi"] == drills["exercises"][0]["payload"]["golden_midi"] == lesson.song.golden_midi
    assert plan["echo_phrases"] == [1, 3, 5, 7]
    assert plan["phrases"] == [4, 4, 3, 3, 6, 6, 3, 3]
    assert sum(plan["phrases"]) == len(lesson.song.golden_midi) == 32
    cursor = 0
    for i, phrase in enumerate(["CDEC", "CDEC", "EFG", "EFG", "GAGFEC", "GAGFEC", "CGC", "CGC"]):
        elapsed = 0
        for j, name in enumerate(phrase):
            note = lesson.song.golden_midi[cursor]
            assert note["midi"] == {"C": 60, "D": 62, "E": 64, "F": 65, "G": 67, "A": 69}[name]
            assert note["start_ms"] == i * 3000 + elapsed
            assert note["duration_ms"] == (375 if len(phrase) == 6 and j < 4 else 1500 if len(phrase) == 3 and j == 2 else 750)
            elapsed += note["duration_ms"]
            cursor += 1
        assert elapsed == 3000
    db.close()


def test_london_bridge_keeps_chord_and_repeats_opening():
    db, user = setup_course()
    seed_section_one(db)
    with pytest.raises(HTTPException) as locked:
        get_course_lesson("s1-u7-drills", db, user)
    assert locked.value.status_code == 403
    prior = db.query(CurriculumLesson).filter_by(slug="s1-u6-song").one()
    db.add(CourseLessonProgress(user_id=user.id, lesson_id=prior.id, status="completed", best_score=900))
    db.commit()
    drills = get_course_lesson("s1-u7-drills", db, user)
    seed_section_one(db, only_unit=7)
    assert get_course_lesson("s1-u7-drills", db, user) == drills
    intro = drills["exercises"][0]["payload"]
    assert intro["activities"][-1]["kind"] == "chord"
    assert intro["activities"][-1]["keys"] == [60, 64, 67]
    lesson = db.query(CurriculumLesson).filter_by(slug="s1-u7-song").one()
    plan = lesson.exercises[0].content["concept"]
    assert lesson.song.title == "London Bridge Is Falling Down"
    assert lesson.song.bpm == 80 and plan["golden_midi"] == intro["golden_midi"] == lesson.song.golden_midi
    assert plan["echo_phrases"] == [4, 5]
    assert plan["phrases"] == [4, 3, 3, 3, 4, 3, 4]
    assert sum(plan["phrases"]) == len(lesson.song.golden_midi) == 24
    elapsed = 0
    for note, name, beats in zip(lesson.song.golden_midi, "GAGFEFGDEFEFGGAGFEFGDGEC",
                                 [1.5, .5, 1, 1] + [1, 1, 2] * 3 + [1.5, .5, 1, 1, 1, 1] + [2] * 5, strict=True):
        assert note["midi"] == {"C": 60, "D": 62, "E": 64, "F": 65, "G": 67, "A": 69}[name]
        assert note["start_ms"] == elapsed and note["duration_ms"] == beats * 750
        elapsed += note["duration_ms"]
    assert elapsed == 24000
    db.close()


def test_row_your_boat_eighth_notes_and_octaves():
    db, user = setup_course()
    seed_section_one(db)
    with pytest.raises(HTTPException) as locked:
        get_course_lesson("s1-u8-drills", db, user)
    assert locked.value.status_code == 403
    prior = db.query(CurriculumLesson).filter_by(slug="s1-u7-song").one()
    db.add(CourseLessonProgress(user_id=user.id, lesson_id=prior.id, status="completed", best_score=900))
    db.commit()
    drills = get_course_lesson("s1-u8-drills", db, user)
    seed_section_one(db, only_unit=8)
    assert get_course_lesson("s1-u8-drills", db, user) == drills
    for item in drills["exercises"][:3]:
        assert item["payload"]["pattern_beats"] == [.5, .5, .5]
        assert item["payload"]["count_in"] == 4
    ear = drills["exercises"][3]["payload"]
    assert ear["target_midi"] == 72 and ear["options"] == ["C4", "C5"]
    lesson = db.query(CurriculumLesson).filter_by(slug="s1-u8-song").one()
    plan = lesson.exercises[0].content["concept"]
    assert lesson.song.title == "Row, Row, Row Your Boat" and lesson.song.bpm == 80
    assert plan["golden_midi"] == drills["exercises"][0]["payload"]["golden_midi"] == lesson.song.golden_midi
    assert plan["phrases"] == [5, 5, 6, 6, 5] and plan["echo_phrases"] == [3]
    melody = [60,60,60,62,64, 64,62,64,65,67] + [72]*3 + [67]*3 + [64]*3 + [60]*3 + [67,65,64,62,60]
    lengths = [1.5,1.5,1,.5,1.5, 1,.5,1,.5,3] + [.5]*12 + [1,.5,1,.5,3]
    elapsed = 0
    for note, midi, beats in zip(lesson.song.golden_midi, melody, lengths, strict=True):
        assert note == {"midi": midi, "start_ms": elapsed, "duration_ms": beats * 750}
        elapsed += beats * 750
    assert elapsed == 18000
    db.close()


def test_baa_baa_black_sheep_keeps_rests_out_of_playable_notes():
    db, user = setup_course()
    seed_section_one(db)
    with pytest.raises(HTTPException) as locked:
        get_course_lesson("s1-u9-drills", db, user)
    assert locked.value.status_code == 403
    prior = db.query(CurriculumLesson).filter_by(slug="s1-u8-song").one()
    db.add(CourseLessonProgress(user_id=user.id, lesson_id=prior.id, status="completed", best_score=900))
    db.commit()
    drills = get_course_lesson("s1-u9-drills", db, user)
    seed_section_one(db, only_unit=9)
    assert get_course_lesson("s1-u9-drills", db, user) == drills
    patterns = [[1, None, 1, 1], [1, 1, None, 1], [.5, .5, None, 1, 1]]
    for item, pattern in zip(drills["exercises"][:3], patterns, strict=True):
        assert item["payload"]["pattern_beats"] == pattern
        assert item["payload"]["count_in"] == 4 and item["payload"]["bpm"] == 80
    lesson = db.query(CurriculumLesson).filter_by(slug="s1-u9-song").one()
    plan = lesson.exercises[0].content["concept"]
    assert lesson.song.title == "Baa, Baa, Black Sheep" and lesson.song.bpm == 80
    notes = lesson.song.golden_midi
    assert notes == plan["golden_midi"] == drills["exercises"][0]["payload"]["golden_midi"]
    assert len(notes) == sum(plan["phrases"]) == 56
    assert [notes[sum(plan["phrases"][:i])]["start_ms"] for i in range(12)] == list(range(0, 36000, 3000))
    assert [i for i, (a, b) in enumerate(zip(notes, notes[1:]))
            if b["start_ms"] > a["start_ms"] + a["duration_ms"]] == [10, 48]
    for i in (10, 48):
        assert notes[i]["midi"] == 65 and notes[i+1]["midi"] == 64
        assert notes[i+1]["start_ms"] - notes[i]["start_ms"] - notes[i]["duration_ms"] == 750
    assert notes[-1] == {"midi": 60, "start_ms": 34500, "duration_ms": 1500}
    db.close()


def test_joy_to_the_world_high_c_and_octave_descent():
    db, user = setup_course()
    seed_section_one(db)
    with pytest.raises(HTTPException) as locked:
        get_course_lesson("s1-u10-drills", db, user)
    assert locked.value.status_code == 403
    prior = db.query(CurriculumLesson).filter_by(slug="s1-u9-song").one()
    db.add(CourseLessonProgress(user_id=user.id, lesson_id=prior.id, status="completed", best_score=900))
    db.commit()
    drills = get_course_lesson("s1-u10-drills", db, user)
    seed_section_one(db, only_unit=10)
    assert get_course_lesson("s1-u10-drills", db, user) == drills
    warmup, match, _, _, ear = [item["payload"] for item in drills["exercises"]]
    assert match["target_midi"] == 72 and match["show_octave"] and 60 in match["options"]
    assert ear["target_midi"] == 72 and ear["options"] == ["C5", "C4"]
    lesson = db.query(CurriculumLesson).filter_by(slug="s1-u10-song").one()
    plan = lesson.exercises[0].content["concept"]
    assert lesson.song.title == "Joy to the World" and lesson.song.bpm == 80
    assert lesson.song.golden_midi == warmup["golden_midi"] == plan["golden_midi"]
    assert plan["phrases"] == warmup["phrases"] == [4, 4, 3, 3, 4, 4, 4, 4, 4, 4]
    assert plan["echo_phrases"] == [6, 7]
    scale = [72, 71, 69, 67, 65, 64, 62, 60]
    melody = scale + [67, 69, 69, 71, 71, 72] + [72, 72, 71, 69, 67, 67, 65, 64] * 2 + scale
    rhythm = [1.5, .5, 1, 1, .5, .5, 1, 2]
    lengths = rhythm + [1, 1, 2] * 2 + [1] * 16 + rhythm
    elapsed = 0
    for note, midi, beats in zip(plan["golden_midi"], melody, lengths, strict=True):
        assert note == {"midi": midi, "start_ms": elapsed, "duration_ms": beats * 750}
        elapsed += beats * 750
    assert elapsed == 30000
    db.close()


def test_this_old_man_unlocks_after_joy_and_keeps_the_opening_echo():
    db, user = setup_course()
    seed_section_one(db)
    with pytest.raises(HTTPException) as locked:
        get_course_lesson("s1-u11-drills", db, user)
    assert locked.value.status_code == 403
    prior = db.query(CurriculumLesson).filter_by(slug="s1-u10-song").one()
    db.add(CourseLessonProgress(user_id=user.id, lesson_id=prior.id, status="completed", best_score=900))
    db.commit()
    drills = get_course_lesson("s1-u11-drills", db, user)
    seed_section_one(db, only_unit=11)
    assert get_course_lesson("s1-u11-drills", db, user) == drills
    warmup, _, _, order, ear = [item["payload"] for item in drills["exercises"]]
    assert warmup["target_midi"] == ear["target_midi"] == 69
    assert ear["options"] == ["G4", "A4"] and order["notes"] == [65, 67, 69, 72]
    lesson = db.query(CurriculumLesson).filter_by(slug="s1-u11-song").one()
    plan = lesson.exercises[0].content["concept"]
    assert lesson.song.title == "This Old Man" and lesson.song.bpm == 80
    assert lesson.song.golden_midi == warmup["golden_midi"] == plan["golden_midi"]
    assert plan["phrases"] == warmup["phrases"] == [3, 3, 4, 3, 6, 6, 3, 4]
    assert plan["echo_phrases"] == [1]
    melody = [67,64,67]*2 + [69,67,65,64, 62,64,65, 64,65,67,60,60,60, 60,60,62,64,65,67, 67,62,62, 65,64,62,60]
    lengths = [1,1,2]*2 + [1,1,1,1, 1,1,2, .5,.5,1,.5,.5,1, .5,.5,.5,.5,1,1, 1,1,2, .5,.5,1,2]
    elapsed = 0
    for note, midi, beats in zip(plan["golden_midi"], melody, lengths, strict=True):
        assert note == {"midi": midi, "start_ms": elapsed, "duration_ms": beats * 750}
        elapsed += beats * 750
    assert elapsed == 24000
    db.close()


def test_moonlight_steps_unlocks_after_this_old_man_and_teaches_b():
    db, user = setup_course()
    seed_section_one(db)
    with pytest.raises(HTTPException) as locked:
        get_course_lesson("s1-u12-drills", db, user)
    assert locked.value.status_code == 403
    prior = db.query(CurriculumLesson).filter_by(slug="s1-u11-song").one()
    db.add(CourseLessonProgress(user_id=user.id, lesson_id=prior.id, status="completed", best_score=900))
    db.commit()
    drills = get_course_lesson("s1-u12-drills", db, user)
    seed_section_one(db, only_unit=12)
    assert get_course_lesson("s1-u12-drills", db, user) == drills
    warmup, _, staff, order, ear = [item["payload"] for item in drills["exercises"]]
    assert warmup["target_midi"] == ear["target_midi"] == 71
    assert staff["staff_note"] == ear["correct_note"] == "B4"
    assert ear["options"] == ["A4", "B4"] and order["notes"] == [67, 69, 71, 72]
    lesson = db.query(CurriculumLesson).filter_by(slug="s1-u12-song").one()
    plan = lesson.exercises[0].content["concept"]
    assert lesson.song.title == "Moonlight Steps" and lesson.song.bpm == 80
    assert lesson.song.golden_midi == warmup["golden_midi"] == plan["golden_midi"]
    assert plan["phrases"] == warmup["phrases"] == [3, 3, 4, 3, 3, 4, 5, 3]
    assert plan["echo_phrases"] == [1, 4]
    melody = [69,71,72]*2 + [72,71,69,67, 64,67,69, 69,71,72, 71,69,67,64, 65,64,62,64,62, 60,67,60]
    lengths = [1,1,2]*2 + [.5,.5,1,2, 1,1,2, 1,1,2, 1,1,1,1, .5,.5,1,1,1, 1,1,2]
    elapsed = 0
    for note, midi, beats in zip(plan["golden_midi"], melody, lengths, strict=True):
        assert note == {"midi": midi, "start_ms": elapsed, "duration_ms": beats * 750}
        elapsed += beats * 750
    assert elapsed == 24000
    db.close()


def test_lightly_row_unlocks_after_moonlight_steps_and_reviews_c_major():
    db, user = setup_course()
    seed_section_one(db)
    with pytest.raises(HTTPException) as locked:
        get_course_lesson("s1-u13-drills", db, user)
    assert locked.value.status_code == 403
    prior = db.query(CurriculumLesson).filter_by(slug="s1-u12-song").one()
    db.add(CourseLessonProgress(user_id=user.id, lesson_id=prior.id, status="completed", best_score=900))
    db.commit()
    drills = get_course_lesson("s1-u13-drills", db, user)
    seed_section_one(db, only_unit=13)
    assert get_course_lesson("s1-u13-drills", db, user) == drills
    warmup, _, staff, order, ear = [item["payload"] for item in drills["exercises"]]
    assert warmup["target_midi"] == ear["target_midi"] == 64
    assert staff["staff_note"] == ear["correct_note"] == "E4"
    assert order["notes"] == [64, 69, 71, 72]
    chord = warmup["activities"][-1]
    assert chord["kind"] == "chord" and chord["keys"] == [60, 64, 67]
    lesson = db.query(CurriculumLesson).filter_by(slug="s1-u13-song").one()
    plan = lesson.exercises[0].content["concept"]
    assert lesson.song.title == "Lightly Row" and lesson.song.bpm == 80
    assert lesson.song.golden_midi == warmup["golden_midi"] == plan["golden_midi"]
    assert plan["phrases"] == warmup["phrases"] == [3, 3, 4, 3, 3, 3, 4, 1]
    assert plan["echo_phrases"] == [4, 5]
    opening = [67, 64, 64, 65, 62, 62]
    melody = opening + [60, 62, 64, 65, 67, 67, 67] + opening + [60, 64, 67, 67, 60]
    lengths = [1, 1, 2] * 2 + [1] * 4 + [1, 1, 2] * 3 + [1] * 4 + [4]
    elapsed = 0
    for note, midi, beats in zip(plan["golden_midi"], melody, lengths, strict=True):
        assert note == {"midi": midi, "start_ms": elapsed, "duration_ms": beats * 750}
        elapsed += beats * 750
    assert elapsed == 24000
    db.close()


def test_sunrise_bells_unlocks_after_lightly_row_and_teaches_f_major():
    db, user = setup_course()
    seed_section_one(db)
    with pytest.raises(HTTPException) as locked:
        get_course_lesson("s1-u14-drills", db, user)
    assert locked.value.status_code == 403
    prior = db.query(CurriculumLesson).filter_by(slug="s1-u13-song").one()
    db.add(CourseLessonProgress(user_id=user.id, lesson_id=prior.id, status="completed", best_score=900))
    db.commit()
    drills = get_course_lesson("s1-u14-drills", db, user)
    seed_section_one(db, only_unit=14)
    assert get_course_lesson("s1-u14-drills", db, user) == drills
    warmup, _, staff, order, ear = [item["payload"] for item in drills["exercises"]]
    assert warmup["target_midi"] == ear["target_midi"] == 65
    assert staff["staff_note"] == ear["correct_note"] == "F4"
    assert order["notes"] == [64, 65, 69, 71]
    chord = warmup["activities"][-1]
    assert chord["kind"] == "chord" and chord["keys"] == [65, 69, 72]
    lesson = db.query(CurriculumLesson).filter_by(slug="s1-u14-song").one()
    plan = lesson.exercises[0].content["concept"]
    assert lesson.song.title == "Sunrise Bells" and lesson.song.bpm == 80
    assert lesson.song.golden_midi == warmup["golden_midi"] == plan["golden_midi"]
    assert plan["phrases"] == warmup["phrases"] == [3, 3, 4, 3, 3, 3, 4, 3]
    assert plan["echo_phrases"] == [4, 5]
    opening = [65, 69, 72, 69, 67, 65]
    melody = opening + [65, 67, 69, 67, 64, 67, 60] + opening + [67, 69, 67, 64, 60, 64, 65]
    lengths = [1, 1, 2] * 2 + [.5, .5, 2, 1] + [1, 1, 2] * 3 + [.5, .5, 1, 2, 1, 1, 2]
    elapsed = 0
    for note, midi, beats in zip(plan["golden_midi"], melody, lengths, strict=True):
        assert note == {"midi": midi, "start_ms": elapsed, "duration_ms": beats * 750}
        elapsed += beats * 750
    assert elapsed == 24000
    db.close()


def test_rain_on_the_window_unlocks_after_sunrise_bells_and_teaches_d_minor():
    db, user = setup_course()
    seed_section_one(db)
    with pytest.raises(HTTPException) as locked:
        get_course_lesson("s1-u15-drills", db, user)
    assert locked.value.status_code == 403
    prior = db.query(CurriculumLesson).filter_by(slug="s1-u14-song").one()
    db.add(CourseLessonProgress(user_id=user.id, lesson_id=prior.id, status="completed", best_score=900))
    db.commit()
    drills = get_course_lesson("s1-u15-drills", db, user)
    seed_section_one(db, only_unit=15)
    assert get_course_lesson("s1-u15-drills", db, user) == drills
    warmup, _, staff, order, ear = [item["payload"] for item in drills["exercises"]]
    assert warmup["target_midi"] == ear["target_midi"] == 62
    assert staff["staff_note"] == ear["correct_note"] == "D4"
    assert order["notes"] == [62, 64, 65, 71]
    chord = warmup["activities"][-1]
    assert chord["kind"] == "chord" and chord["keys"] == [62, 65, 69]
    lesson = db.query(CurriculumLesson).filter_by(slug="s1-u15-song").one()
    plan = lesson.exercises[0].content["concept"]
    assert lesson.song.title == "Rain on the Window" and lesson.song.bpm == 80
    assert lesson.song.golden_midi == warmup["golden_midi"] == plan["golden_midi"]
    assert plan["phrases"] == warmup["phrases"] == [4, 3, 5, 3] * 2
    assert plan["echo_phrases"] == [4, 5]
    opening = [62, 65, 69, 65, 64, 64, 62]
    melody = opening + [65, 67, 69, 67, 65, 64, 60, 62] + opening + [69, 67, 65, 64, 60, 62, 65, 62]
    lengths = ([1] * 6 + [2, .5, .5] + [1] * 5 + [2]) * 2
    elapsed = 0
    for note, midi, beats in zip(plan["golden_midi"], melody, lengths, strict=True):
        assert note == {"midi": midi, "start_ms": elapsed, "duration_ms": beats * 750}
        elapsed += beats * 750
    assert elapsed == 24000
    db.close()


def test_riverboat_song_unlocks_after_rain_and_teaches_g_major():
    db, user = setup_course()
    seed_section_one(db)
    with pytest.raises(HTTPException) as locked:
        get_course_lesson("s1-u16-drills", db, user)
    assert locked.value.status_code == 403
    prior = db.query(CurriculumLesson).filter_by(slug="s1-u15-song").one()
    db.add(CourseLessonProgress(user_id=user.id, lesson_id=prior.id, status="completed", best_score=900))
    db.commit()
    drills = get_course_lesson("s1-u16-drills", db, user)
    seed_section_one(db, only_unit=16)
    assert get_course_lesson("s1-u16-drills", db, user) == drills
    warmup, _, staff, order, ear = [item["payload"] for item in drills["exercises"]]
    assert warmup["target_midi"] == ear["target_midi"] == 67
    assert staff["staff_note"] == ear["correct_note"] == "G4"
    assert order["notes"] == [62, 64, 65, 67]
    chord = warmup["activities"][-1]
    assert chord["kind"] == "chord" and chord["keys"] == [62, 67, 71]
    lesson = db.query(CurriculumLesson).filter_by(slug="s1-u16-song").one()
    plan = lesson.exercises[0].content["concept"]
    assert lesson.song.title == "Riverboat Song" and lesson.song.bpm == 80
    assert lesson.song.golden_midi == warmup["golden_midi"] == plan["golden_midi"]
    assert plan["phrases"] == warmup["phrases"] == [3, 3, 5, 3] * 2
    assert plan["echo_phrases"] == [4, 5]
    opening = [62, 67, 71, 71, 69, 67]
    melody = opening + [67, 69, 71, 69, 67, 64, 62, 62] + opening + [71, 69, 67, 64, 69, 62, 71, 67]
    lengths = [1, 1, 2, 1.5, .5, 2, .5, .5, 1, 1, 1, 1, 1, 2] * 2
    elapsed = 0
    for note, midi, beats in zip(plan["golden_midi"], melody, lengths, strict=True):
        assert note == {"midi": midi, "start_ms": elapsed, "duration_ms": beats * 750}
        elapsed += beats * 750
    assert elapsed == 24000
    db.close()


def test_firefly_trail_unlocks_after_riverboat_and_keeps_a_minor_rests():
    db, user = setup_course()
    seed_section_one(db)
    with pytest.raises(HTTPException) as locked:
        get_course_lesson("s1-u17-drills", db, user)
    assert locked.value.status_code == 403
    prior = db.query(CurriculumLesson).filter_by(slug="s1-u16-song").one()
    db.add(CourseLessonProgress(user_id=user.id, lesson_id=prior.id, status="completed", best_score=900))
    db.commit()
    drills = get_course_lesson("s1-u17-drills", db, user)
    seed_section_one(db, only_unit=17)
    assert get_course_lesson("s1-u17-drills", db, user) == drills
    warmup, _, staff, order, ear = [item["payload"] for item in drills["exercises"]]
    assert warmup["target_midi"] == ear["target_midi"] == 69
    assert staff["staff_note"] == ear["correct_note"] == "A4"
    assert order["notes"] == [62, 65, 67, 69]
    chord = warmup["activities"][-1]
    assert chord["kind"] == "chord" and chord["keys"] == [60, 64, 69]
    lesson = db.query(CurriculumLesson).filter_by(slug="s1-u17-song").one()
    plan = lesson.exercises[0].content["concept"]
    assert lesson.song.title == "Firefly Trail" and lesson.song.bpm == 80
    assert lesson.song.golden_midi == warmup["golden_midi"] == plan["golden_midi"]
    assert plan["phrases"] == warmup["phrases"] == [4, 3, 5, 3] * 2
    assert plan["echo_phrases"] == [4, 5]
    opening = [60, 64, 69, 64, 69, 67, 64]
    melody = opening + [65, 64, 62, 60, 62, 64, 67, 69] + opening + [72, 71, 69, 67, 64, 60, 64, 69]
    starts = [0, 1, 2, 3, 4, 5, 7, 8, 8.5, 9, 10, 11, 12, 13, 14]
    lengths = [1] * 7 + [.5, .5] + [1] * 5 + [2]
    expected = [(bar + beat, duration) for bar in (0, 16) for beat, duration in zip(starts, lengths, strict=True)]
    for note, midi, (beat, length) in zip(plan["golden_midi"], melody, expected, strict=True):
        assert note == {"midi": midi, "start_ms": beat * 750, "duration_ms": length * 750}
    db.close()


def test_lantern_walk_unlocks_after_firefly_trail_and_teaches_e_minor():
    db, user = setup_course()
    seed_section_one(db)
    with pytest.raises(HTTPException) as locked:
        get_course_lesson("s1-u18-drills", db, user)
    assert locked.value.status_code == 403
    prior = db.query(CurriculumLesson).filter_by(slug="s1-u17-song").one()
    db.add(CourseLessonProgress(user_id=user.id, lesson_id=prior.id, status="completed", best_score=900))
    db.commit()
    drills = get_course_lesson("s1-u18-drills", db, user)
    seed_section_one(db, only_unit=18)
    assert get_course_lesson("s1-u18-drills", db, user) == drills
    warmup, _, staff, order, ear = [item["payload"] for item in drills["exercises"]]
    assert warmup["target_midi"] == ear["target_midi"] == 64
    assert staff["staff_note"] == ear["correct_note"] == "E4"
    assert order["notes"] == [62, 64, 67, 69]
    chord = warmup["activities"][-1]
    assert chord["kind"] == "chord" and chord["keys"] == [64, 67, 71]
    lesson = db.query(CurriculumLesson).filter_by(slug="s1-u18-song").one()
    plan = lesson.exercises[0].content["concept"]
    assert lesson.song.title == "Lantern Walk" and lesson.song.bpm == 80
    assert lesson.song.golden_midi == warmup["golden_midi"] == plan["golden_midi"]
    assert plan["phrases"] == warmup["phrases"] == [4, 4, 4, 3, 4, 4, 5, 3]
    assert plan["echo_phrases"] == [4, 5]
    opening = [64, 67, 71, 67, 71, 69, 67, 64]
    melody = opening + [67, 67, 69, 71, 69, 67, 64] + opening + [62, 64, 67, 69, 67, 71, 67, 64]
    rhythm = [1, .5, .5, 2, 1.5, .5, 1, 1]
    lengths = rhythm + [.5, .5, 1, 2, 1, 1, 2] + rhythm + [1, .5, .5, 1, 1, 1, 1, 2]
    elapsed = 0
    for note, midi, beats in zip(plan["golden_midi"], melody, lengths, strict=True):
        assert note == {"midi": midi, "start_ms": elapsed, "duration_ms": beats * 750}
        elapsed += beats * 750
    assert elapsed == 24000
    db.close()


def test_secret_door_unlocks_after_lantern_walk_and_teaches_b_diminished():
    db, user = setup_course()
    seed_section_one(db)
    with pytest.raises(HTTPException) as locked:
        get_course_lesson("s1-u19-drills", db, user)
    assert locked.value.status_code == 403
    prior = db.query(CurriculumLesson).filter_by(slug="s1-u18-song").one()
    db.add(CourseLessonProgress(user_id=user.id, lesson_id=prior.id, status="completed", best_score=900))
    db.commit()
    drills = get_course_lesson("s1-u19-drills", db, user)
    seed_section_one(db, only_unit=19)
    assert get_course_lesson("s1-u19-drills", db, user) == drills
    warmup, _, staff, order, ear = [item["payload"] for item in drills["exercises"]]
    assert warmup["target_midi"] == ear["target_midi"] == 71
    assert staff["staff_note"] == ear["correct_note"] == "B4"
    assert order["notes"] == [64, 67, 69, 71]
    chord = warmup["activities"][-1]
    assert chord["kind"] == "chord" and chord["keys"] == [62, 65, 71]
    lesson = db.query(CurriculumLesson).filter_by(slug="s1-u19-song").one()
    plan = lesson.exercises[0].content["concept"]
    assert lesson.song.title == "The Secret Door" and lesson.song.bpm == 80
    assert lesson.song.golden_midi == warmup["golden_midi"] == plan["golden_midi"]
    assert plan["phrases"] == warmup["phrases"] == [4, 4, 5, 3, 4, 4, 4, 3]
    assert plan["echo_phrases"] == [4, 5]
    opening = [62, 65, 71, 72, 72, 71, 69, 67]
    melody = opening + [65, 65, 64, 62, 65, 64, 67, 72] + opening + [60, 62, 65, 71, 72, 67, 72]
    rhythm = [1, 1, 1, 1, 1, .5, .5, 2]
    lengths = rhythm + [.5, .5, 1, 1, 1, 1, 1, 2] + rhythm + [1, 1, 1, 1, 1, 1, 2]
    elapsed = 0
    for note, midi, beats in zip(plan["golden_midi"], melody, lengths, strict=True):
        assert note == {"midi": midi, "start_ms": elapsed, "duration_ms": beats * 750}
        elapsed += beats * 750
    assert elapsed == 24000
    db.close()


def test_coming_home_unlocks_after_secret_door_and_teaches_c_major_first_inversion():
    db, user = setup_course()
    seed_section_one(db)
    with pytest.raises(HTTPException) as locked:
        get_course_lesson("s1-u20-drills", db, user)
    assert locked.value.status_code == 403
    prior = db.query(CurriculumLesson).filter_by(slug="s1-u19-song").one()
    db.add(CourseLessonProgress(user_id=user.id, lesson_id=prior.id, status="completed", best_score=900))
    db.commit()
    drills = get_course_lesson("s1-u20-drills", db, user)
    seed_section_one(db, only_unit=20)
    assert get_course_lesson("s1-u20-drills", db, user) == drills
    warmup, match, staff, order, ear = [item["payload"] for item in drills["exercises"]]
    assert warmup["target_midi"] == ear["target_midi"] == 72
    assert staff["staff_note"] == ear["correct_note"] == "C5"
    assert match["show_octave"] and ear["options"] == ["C4", "C5"]
    assert order["notes"] == [64, 69, 71, 72]
    chord = warmup["activities"][-1]
    assert chord["kind"] == "chord" and chord["keys"] == [64, 67, 72]
    lesson = db.query(CurriculumLesson).filter_by(slug="s1-u20-song").one()
    plan = lesson.exercises[0].content["concept"]
    assert lesson.song.title == "Coming Home" and lesson.song.bpm == 80
    assert lesson.song.golden_midi == warmup["golden_midi"] == plan["golden_midi"]
    assert plan["phrases"] == warmup["phrases"] == [4, 4, 5, 4, 4, 4, 5, 3]
    assert plan["echo_phrases"] == [4, 5]
    opening = [60, 64, 67, 72, 72, 71, 69, 67]
    melody = opening + [69, 67, 65, 64, 62, 62, 65, 71, 72] + opening + [65, 64, 62, 65, 71, 64, 67, 72]
    rhythm = [1, 1, 1, 1, 1.5, .5, 1, 1, 1, .5, .5, 1, 1]
    lengths = rhythm + [1, 1, 1, 1] + rhythm + [1, 1, 2]
    elapsed = 0
    for note, midi, beats in zip(plan["golden_midi"], melody, lengths, strict=True):
        assert note == {"midi": midi, "start_ms": elapsed, "duration_ms": beats * 750}
        elapsed += beats * 750
    assert elapsed == 24000
    db.close()


def test_kite_in_the_wind_unlocks_after_coming_home_and_keeps_both_rests():
    db, user = setup_course()
    seed_section_one(db)
    with pytest.raises(HTTPException) as locked:
        get_course_lesson("s1-u21-drills", db, user)
    assert locked.value.status_code == 403
    prior = db.query(CurriculumLesson).filter_by(slug="s1-u20-song").one()
    db.add(CourseLessonProgress(user_id=user.id, lesson_id=prior.id, status="completed", best_score=900))
    db.commit()
    drills = get_course_lesson("s1-u21-drills", db, user)
    seed_section_one(db, only_unit=21)
    assert get_course_lesson("s1-u21-drills", db, user) == drills
    warmup, _, staff, order, ear = [item["payload"] for item in drills["exercises"]]
    assert warmup["target_midi"] == ear["target_midi"] == 65
    assert staff["staff_note"] == ear["correct_note"] == "F4"
    assert order["notes"] == [64, 65, 71, 72]
    chord = warmup["activities"][-1]
    assert chord["kind"] == "chord" and chord["keys"] == [60, 65, 69]
    lesson = db.query(CurriculumLesson).filter_by(slug="s1-u21-song").one()
    plan = lesson.exercises[0].content["concept"]
    assert lesson.song.title == "Kite in the Wind" and lesson.song.bpm == 80
    assert lesson.song.golden_midi == warmup["golden_midi"] == plan["golden_midi"]
    assert plan["phrases"] == warmup["phrases"] == [4, 4, 5, 3] * 2
    assert plan["echo_phrases"] == [4, 5]
    opening = [60, 65, 69, 67, 65, 65, 69, 67]
    melody = opening + [65, 64, 62, 64, 65, 60, 65, 69] + opening + [72, 69, 67, 65, 64, 60, 69, 65]
    lengths = [1, 1, 1, 1, .5, .5, 1, 1, 1, .5, .5, 1, 1, 1, 1, 2] * 2
    elapsed = 0
    for i, (note, midi, beats) in enumerate(zip(plan["golden_midi"], melody, lengths, strict=True)):
        if i in (6, 22):
            elapsed += 750
        assert note == {"midi": midi, "start_ms": elapsed, "duration_ms": beats * 750}
        elapsed += beats * 750
    assert elapsed == 24000
    db.close()


def test_beacon_hill_unlocks_after_kite_and_adds_f_to_g_major():
    db, user = setup_course()
    seed_section_one(db)
    with pytest.raises(HTTPException) as locked:
        get_course_lesson("s1-u22-drills", db, user)
    assert locked.value.status_code == 403
    prior = db.query(CurriculumLesson).filter_by(slug="s1-u21-song").one()
    db.add(CourseLessonProgress(user_id=user.id, lesson_id=prior.id, status="completed", best_score=900))
    db.commit()
    drills = get_course_lesson("s1-u22-drills", db, user)
    seed_section_one(db, only_unit=22)
    assert get_course_lesson("s1-u22-drills", db, user) == drills
    warmup, _, staff, order, ear = [item["payload"] for item in drills["exercises"]]
    assert warmup["target_midi"] == ear["target_midi"] == 67
    assert staff["staff_note"] == ear["correct_note"] == "G4"
    assert order["notes"] == [65, 67, 71, 72]
    chord = warmup["activities"][-1]
    assert chord["kind"] == "chord" and chord["keys"] == [62, 65, 67, 71]
    lesson = db.query(CurriculumLesson).filter_by(slug="s1-u22-song").one()
    plan = lesson.exercises[0].content["concept"]
    assert lesson.song.title == "Beacon Hill" and lesson.song.bpm == 80
    assert lesson.song.golden_midi == warmup["golden_midi"] == plan["golden_midi"]
    assert plan["phrases"] == warmup["phrases"] == [4, 4, 5, 3] * 2
    assert plan["echo_phrases"] == [4, 5]
    opening = [62, 65, 67, 71, 72, 71, 69, 67]
    melody = opening + [64, 67, 67, 69, 67, 65, 64, 62] + opening + [67, 65, 62, 65, 71, 72, 67, 72]
    lengths = [1, 1, 1, 1, 1.5, .5, 1, 1, 1, .5, .5, 1, 1, 1, 1, 2] * 2
    elapsed = 0
    for note, midi, beats in zip(plan["golden_midi"], melody, lengths, strict=True):
        assert note == {"midi": midi, "start_ms": elapsed, "duration_ms": beats * 750}
        elapsed += beats * 750
    assert elapsed == 24000
    db.close()


def test_paper_boats_unlocks_after_beacon_hill_and_adds_b_to_c_major():
    db, user = setup_course()
    seed_section_one(db)
    with pytest.raises(HTTPException) as locked:
        get_course_lesson("s1-u23-drills", db, user)
    assert locked.value.status_code == 403
    prior = db.query(CurriculumLesson).filter_by(slug="s1-u22-song").one()
    db.add(CourseLessonProgress(user_id=user.id, lesson_id=prior.id, status="completed", best_score=900))
    db.commit()
    drills = get_course_lesson("s1-u23-drills", db, user)
    seed_section_one(db, only_unit=23)
    assert get_course_lesson("s1-u23-drills", db, user) == drills
    warmup, _, staff, order, ear = [item["payload"] for item in drills["exercises"]]
    assert warmup["target_midi"] == ear["target_midi"] == 71
    assert staff["staff_note"] == ear["correct_note"] == "B4"
    assert order["notes"] == [65, 67, 71, 72]
    chord = warmup["activities"][-1]
    assert chord["kind"] == "chord" and chord["keys"] == [60, 64, 67, 71]
    lesson = db.query(CurriculumLesson).filter_by(slug="s1-u23-song").one()
    plan = lesson.exercises[0].content["concept"]
    assert lesson.song.title == "Paper Boats" and lesson.song.bpm == 80
    assert lesson.song.golden_midi == warmup["golden_midi"] == plan["golden_midi"]
    assert plan["phrases"] == warmup["phrases"] == [4, 3, 5, 4, 4, 3, 5, 3]
    assert plan["echo_phrases"] == [4, 5]
    opening = [60, 64, 67, 71, 71, 72, 67]
    melody = opening + [64, 62, 60, 62, 64, 62, 65, 67, 71] + opening + [65, 64, 62, 67, 71, 72, 67, 60]
    rhythm = [1, 1, 1, 1, 1, 1, 2, 1, .5, .5, 1, 1]
    lengths = rhythm + [1, 1, 1, 1] + rhythm + [1, 1, 2]
    elapsed = 0
    for note, midi, beats in zip(plan["golden_midi"], melody, lengths, strict=True):
        assert note == {"midi": midi, "start_ms": elapsed, "duration_ms": beats * 750}
        elapsed += beats * 750
    assert elapsed == 24000
    db.close()


def test_evening_tide_unlocks_after_paper_boats_and_teaches_am7():
    db, user = setup_course()
    seed_section_one(db)
    with pytest.raises(HTTPException) as locked:
        get_course_lesson("s1-u24-drills", db, user)
    assert locked.value.status_code == 403
    prior = db.query(CurriculumLesson).filter_by(slug="s1-u23-song").one()
    db.add(CourseLessonProgress(user_id=user.id, lesson_id=prior.id, status="completed", best_score=900))
    db.commit()
    drills = get_course_lesson("s1-u24-drills", db, user)
    seed_section_one(db, only_unit=24)
    assert get_course_lesson("s1-u24-drills", db, user) == drills
    warmup, _, staff, order, ear = [item["payload"] for item in drills["exercises"]]
    assert warmup["target_midi"] == ear["target_midi"] == 69
    assert staff["staff_note"] == ear["correct_note"] == "A4"
    assert order["notes"] == [65, 67, 69, 71]
    chord = warmup["activities"][-1]
    assert chord["kind"] == "chord" and chord["keys"] == [60, 64, 67, 69]
    lesson = db.query(CurriculumLesson).filter_by(slug="s1-u24-song").one()
    plan = lesson.exercises[0].content["concept"]
    assert lesson.song.title == "Evening Tide" and lesson.song.bpm == 80
    assert lesson.song.golden_midi == warmup["golden_midi"] == plan["golden_midi"]
    assert plan["phrases"] == warmup["phrases"] == [4, 3, 5, 3] * 2
    assert plan["echo_phrases"] == [4, 5]
    opening = [60, 64, 67, 69, 69, 67, 64]
    melody = opening + [64, 64, 62, 60, 62, 64, 67, 69] + opening + [62, 64, 67, 71, 67, 64, 67, 69]
    lengths = [1, 1, 1, 1, 1.5, .5, 2, .5, .5, 1, 1, 1, 1, 1, 2] * 2
    elapsed = 0
    for note, midi, beats in zip(plan["golden_midi"], melody, lengths, strict=True):
        assert note == {"midi": midi, "start_ms": elapsed, "duration_ms": beats * 750}
        elapsed += beats * 750
    assert elapsed == 24000
    db.close()


def test_stepping_stones_unlocks_after_evening_tide_and_teaches_dm7():
    db, user = setup_course()
    seed_section_one(db)
    with pytest.raises(HTTPException) as locked:
        get_course_lesson("s1-u25-drills", db, user)
    assert locked.value.status_code == 403
    prior = db.query(CurriculumLesson).filter_by(slug="s1-u24-song").one()
    db.add(CourseLessonProgress(user_id=user.id, lesson_id=prior.id, status="completed", best_score=900))
    db.commit()
    drills = get_course_lesson("s1-u25-drills", db, user)
    seed_section_one(db, only_unit=25)
    assert get_course_lesson("s1-u25-drills", db, user) == drills
    warmup, _, staff, order, ear = [item["payload"] for item in drills["exercises"]]
    assert warmup["target_midi"] == ear["target_midi"] == 62
    assert staff["staff_note"] == ear["correct_note"] == "D4"
    assert order["notes"] == [62, 67, 69, 71]
    chord = warmup["activities"][-1]
    assert chord["kind"] == "chord" and chord["keys"] == [62, 65, 69, 72]
    lesson = db.query(CurriculumLesson).filter_by(slug="s1-u25-song").one()
    plan = lesson.exercises[0].content["concept"]
    assert lesson.song.title == "Stepping Stones" and lesson.song.bpm == 80
    assert lesson.song.golden_midi == warmup["golden_midi"] == plan["golden_midi"]
    assert plan["phrases"] == warmup["phrases"] == [4, 4, 4, 4, 4, 4, 5, 3]
    assert plan["echo_phrases"] == [4, 5]
    opening = [62, 65, 69, 72, 72, 69, 67, 65]
    melody = opening + [62, 65, 67, 71, 60, 64, 67, 71] + opening + [69, 67, 65, 64, 60, 62, 69, 62]
    rhythm = [1, 1, 1, 1, 1, .5, .5, 2]
    lengths = rhythm + [1] * 8 + rhythm + [.5, .5, 1, 1, 1, 1, 1, 2]
    elapsed = 0
    for note, midi, beats in zip(plan["golden_midi"], melody, lengths, strict=True):
        assert note == {"midi": midi, "start_ms": elapsed, "duration_ms": beats * 750}
        elapsed += beats * 750
    assert elapsed == 24000
    db.close()


def test_section_one_unlocks_in_order_across_reseed_and_finishes_once():
    db, user = setup_course()
    seed_section_one(db)
    lessons = select_course_path(db, user.id).lessons
    ids = [lesson.id for lesson in lessons]
    assert len(ids) == 50
    for i, lesson in enumerate(lessons):
        if i == 20:
            seed_section_one(db)
            assert [node.id for node in select_course_path(db, user.id).lessons] == ids
        assert lesson.slug == f"s1-u{i // 2 + 1}-{'song' if i % 2 else 'drills'}"
        assert get_course_lesson(str(lesson.id), db, user)["slug"] == lesson.slug
        if i == len(lessons) - 1:
            break
        with pytest.raises(HTTPException) as locked:
            get_course_lesson(lessons[i + 1].slug, db, user)
        assert locked.value.status_code == 403
        db.add(CourseLessonProgress(user_id=user.id, lesson_id=lesson.id, status="completed", best_score=600))
        db.commit()
    # Keep review priority out of this pass-boundary test.
    db.add(CourseLessonAttempt(user_id=user.id, lesson_id=ids[0], step="review_complete", target_note="C4", correct=True))
    db.commit()
    for count, score, xp, stars in [(16, 500, 0, 0), (20, 625, 25, 1), (32, 1000, 10, 3), (32, 1000, 0, 3)]:
        perf = standard_take(db, user, lesson)
        perf.presses = perf.presses[:count]
        result = complete_course_lesson(str(ids[-1]), LessonCompleteIn(performance=perf), db, user)
        assert result["score"] == score
        assert result["xp_awarded"] == xp and result["best_stars"] == stars
        assert not result["next_unlocked"] and result["next_lesson_slug"] is None
        target = get_course(db, user)["continue_target"]
        assert target["href"] == ("/library" if stars else "/course/lessons/s1-u25-song")
    db.close()
