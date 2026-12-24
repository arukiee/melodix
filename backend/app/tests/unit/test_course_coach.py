from app.tests.unit.course_song_fixture import standard_take
import asyncio
from unittest.mock import patch

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.api.course import (CourseAttemptIn, LessonCompleteIn, coach_lesson_run, complete_course_lesson,
                            submit_course_attempt)
from app.services.student_summary import skill_mastery
from datetime import datetime, timezone
from app.core.database import Base
from app.db.seed_section_one import seed_section_one
from app.models.curriculum import CurriculumLesson
from app.models.user import User
from app.services.ai_coach.coaching_service import rule_feedback

OLLAMA = "app.services.ai_coach.coaching_service.generate_ollama_completion"


@pytest.fixture
def learner():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        seed_section_one(db)
        user = User(email="coach@example.com", full_name="Coach Student", role="STUDENT")
        db.add(user)
        db.commit()
        yield db, user


def run_drills(db, user, answers):
    lesson = db.query(CurriculumLesson).filter_by(slug="s1-u1-drills").one()
    for exercise, given in zip(lesson.exercises, answers):
        submit_course_attempt(CourseAttemptIn(exercise_id=exercise.id, answer_given=given, input_source="on_screen"), db, user)
    return complete_course_lesson(lesson.slug, LessonCompleteIn(), db, user)


async def offline(_prompt):
    return ""


def test_coach_needs_a_saved_run(learner):
    db, user = learner
    with pytest.raises(HTTPException) as missing:
        asyncio.run(coach_lesson_run("s1-u1-drills", db, user))
    assert missing.value.status_code == 404


def test_fallback_uses_only_the_server_score_and_real_mistakes(learner):
    db, user = learner
    result = run_drills(db, user, ("D4", "C4", "C4"))
    with patch(OLLAMA, offline):
        reply = asyncio.run(coach_lesson_run("s1-u1-drills", db, user))
    assert reply["source"] == "rules"
    assert f"{result['score']}/1000" in reply["message"] and "C4" in reply["message"]


def test_ollama_may_only_add_encouragement_without_facts(learner):
    db, user = learner
    run_drills(db, user, ("C4", "C4", "C4"))

    async def encouraging(_prompt):
        return '{"message": "Brilliant work, keep it up!"}'

    async def inventing(_prompt):
        return '{"message": "Amazing, you got 990 points!"}'

    async def swapped_note(_prompt):
        return '{"message": "Play D where E is needed."}'

    with patch(OLLAMA, encouraging):
        reply = asyncio.run(coach_lesson_run("s1-u1-drills", db, user))
    assert reply["source"] == "ollama" and reply["message"].startswith("Brilliant work") and "1000/1000" in reply["message"]
    assert "next lesson" not in reply["message"]
    for fake in (inventing, swapped_note):
        with patch(OLLAMA, fake):
            assert asyncio.run(coach_lesson_run("s1-u1-drills", db, user))["source"] == "rules"


def test_song_note_results_feed_mastery_and_coach(learner):
    db, user = learner
    run_drills(db, user, ("C4", "C4", "C4"))
    song = db.query(CurriculumLesson).filter_by(slug="s1-u1-song").one()
    golden = song.song.golden_midi
    perf = standard_take(db, user, song)
    perf.presses[0].pitch = 62
    perf.presses[0].up_ms = 500
    perf.presses[1].down_ms -= 200
    perf.presses.pop(2)
    for i, key in enumerate(perf.presses):
        key.id = i
    complete_course_lesson(song.slug, LessonCompleteIn(performance=perf), db, user)
    with patch(OLLAMA, offline):
        reply = asyncio.run(coach_lesson_run(song.slug, db, user))
    assert "882/1000" in reply["message"] and "played D4 where the song needed E4" in reply["message"]
    assert "1 note was missed" in reply["message"]
    c4 = skill_mastery(db, user.id, datetime.now(timezone.utc))["C4"]
    assert c4["answer_count"] == 3 + sum(n["midi"] == 60 for n in golden)


def test_song_rules_name_the_wrong_note_and_timing():
    text = rule_feedback({"score": 450, "passed": False, "pass_score": 600, "missed_skills": [],
                          "song": {"missed": 2, "early": 3, "late": 1, "wrong_pairs": [["E4", "D4"]]}})
    assert "450/1000" in text and "played D4 where the song needed E4" in text and "too early" in text and "2 notes were missed" in text


def test_review_drills_only_the_three_weakest_notes(learner):
    from app.api.course import start_review
    from app.core.mastery_config import SKILL_MIN_ANSWERS
    from app.models.course_lesson import CourseLessonAttempt
    db, user = learner
    lesson = db.query(CurriculumLesson).filter_by(slug="s1-u1-drills").one()
    now = datetime.now(timezone.utc)
    for wrong, note in enumerate(("G4", "F4", "E4", "D4", "C4")):  # C4 weakest, G4 least weak
        for i in range(SKILL_MIN_ANSWERS + 2):
            db.add(CourseLessonAttempt(user_id=user.id, lesson_id=lesson.id, step="locate_note", target_note=note,
                                       played_note="A4", correct=i >= wrong + 1 and i % 3 == 0, created_at=now))
    db.commit()
    targets = {round_["target"] for round_ in start_review(db, user)["rounds"]}
    assert len(targets) == 3 and "C4" in targets and "G4" not in targets


def test_song_suggestions_after_unit_seven_check_real_notes(learner):
    from app.api.course import get_course
    from app.db.seed_notes import SONG_DEFINITIONS, midi_to_name
    from app.models.course_lesson import CourseLessonProgress
    from app.models.song import Song
    from app.models.transcription import Transcription
    from app.models.transcription_note import TranscriptionNote
    db, user = learner
    # The seeding helper also runs create_all on the app's default database, so the seeded notes are copied here instead.
    for spec in SONG_DEFINITIONS:
        song = Song(title=spec["title"], source_type="MIDI", is_public=True)
        db.add(song)
        db.flush()
        transcription = Transcription(song_id=song.id, audio_asset_id=song.id, processing_job_id=song.id, model_version="seed")
        db.add(transcription)
        db.flush()
        db.add_all(TranscriptionNote(transcription_id=transcription.id, sequence_index=i, midi_number=midi,
                                     note_name=midi_to_name(midi), start_time=i * .5, end_time=i * .5 + .5, duration=.5)
                   for i, midi in enumerate(spec["notes"]))
    db.commit()
    assert get_course(db, user)["song_suggestions"] == []
    for lesson in db.query(CurriculumLesson).filter(CurriculumLesson.slug.in_(
            [f"s1-u{unit}-{kind}" for unit in range(1, 8) if unit != 4 for kind in ("drills", "song")])):
        db.add(CourseLessonProgress(user_id=user.id, lesson_id=lesson.id, status="completed", best_score=1000,
                                    completed_at=datetime.now(timezone.utc)))
    db.commit()
    picks = {item["title"]: item for item in get_course(db, user)["song_suggestions"]}
    assert picks["Mary Had a Little Lamb"]["ready"] and picks["Ode to Joy"]["ready"]
    assert picks["Twinkle Twinkle Little Star"]["missing_notes"] == ["A4"]
    for lesson in db.query(CurriculumLesson).filter(CurriculumLesson.slug.in_(["s1-u4-drills", "s1-u4-song"])):
        db.add(CourseLessonProgress(user_id=user.id, lesson_id=lesson.id, status="completed", best_score=1000,
                                    completed_at=datetime.now(timezone.utc)))
    db.commit()
    picks = {item["title"]: item for item in get_course(db, user)["song_suggestions"]}
    assert picks["Twinkle Twinkle Little Star"]["ready"]
