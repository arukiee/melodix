"""Seed the data-driven ear-first Units 1 and 2 curriculum.

The seed is additive and idempotent: it only creates or updates records identified
by the slugs declared here.
"""

import os
import sys

from sqlalchemy.orm import Session

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

from app.core.database import SessionLocal
from app.models.curriculum import (
    CurriculumExercise,
    CurriculumLesson,
    CurriculumModule,
    CurriculumUnit,
    LearningPath,
)


COURSE = {
    "path": {
        "title": "Ear-First Piano Foundations",
        "slug": "ear-first-piano-foundations",
        "description": "Hear, find, play, and name the notes of the piano.",
    },
    "modules": [
        {
            "title": "Unit 1: Middle C Region",
            "slug": "ear-unit-1-middle-c-region",
            "description": "Learn C through G one sound at a time.",
            "unlocked": True,
            "lessons": [
                ("hear-c", "Hear and Find C", "C4", "C", "C is the white key just left of the group of two black keys.", ["C", "D", "E", "F", "G"]),
                ("hear-d", "Hear and Find D", "D4", "D", "D is the white key between the two black keys.", ["C", "D", "E", "F", "G"]),
                ("hear-e", "Hear and Find E", "E4", "E", "E is the white key just right of the group of two black keys.", ["C", "D", "E", "F", "G"]),
                ("hear-f", "Hear and Find F", "F4", "F", "F is the white key just left of the group of three black keys.", ["C", "D", "E", "F", "G"]),
                ("hear-g", "Hear and Find G", "G4", "G", "G is the white key between the first two black keys in the group of three.", ["C", "D", "E", "F", "G"]),
            ],
        },
        {
            "title": "Unit 2: White-Key Octave",
            "slug": "ear-unit-2-white-key-octave",
            "description": "Extend the same ear-first method through A and B and across registers.",
            "unlocked": False,
            "lessons": [
                ("hear-a", "Hear and Find A", "A4", "A", "A is the white key between the second and third black keys in the group of three.", ["A", "B", "C", "D", "E"]),
                ("hear-b", "Hear and Find B", "B4", "B", "B is the white key just right of the group of three black keys.", ["A", "B", "C", "D", "E"]),
                ("octave-c", "Same Note, New Register", "C5", "C", "C is the white key just left of the group of two black keys.", ["C", "D", "E", "F", "G"]),
            ],
        },
    ],
}


def seed_ear_course(db: Session) -> None:
    path = db.query(LearningPath).filter_by(slug=COURSE["path"]["slug"]).first()
    if path is None:
        path = LearningPath(
            title=COURSE["path"]["title"],
            slug=COURSE["path"]["slug"],
            description=COURSE["path"]["description"],
            target_role="STUDENT",
            display_order=1,
            is_published=True,
        )
        db.add(path)
        db.flush()

    for module_order, module_data in enumerate(COURSE["modules"], 1):
        module = db.query(CurriculumModule).filter_by(slug=module_data["slug"]).first()
        if module is None:
            module = CurriculumModule(
                path_id=path.id,
                title=module_data["title"],
                slug=module_data["slug"],
                description=module_data["description"],
                display_order=module_order,
                is_unlocked_by_default=module_data["unlocked"],
            )
            db.add(module)
            db.flush()

        unit_slug = f"{module_data['slug']}-unit"
        unit = db.query(CurriculumUnit).filter_by(slug=unit_slug).first()
        if unit is None:
            unit = CurriculumUnit(
                module_id=module.id,
                title=module_data["title"],
                slug=unit_slug,
                display_order=1,
            )
            db.add(unit)
            db.flush()

        for lesson_order, (slug, title, note, pitch_class, teaching_text, options) in enumerate(module_data["lessons"], 1):
            lesson = db.query(CurriculumLesson).filter_by(slug=f"ear-{slug}").first()
            if lesson is None:
                lesson = CurriculumLesson(
                    unit_id=unit.id,
                    title=title,
                    slug=f"ear-{slug}",
                    learning_goal=f"Hear {pitch_class} before naming and playing it.",
                    estimated_time=5,
                    difficulty="BEGINNER",
                    required_skills=[],
                    skills_taught=[f"Ear training: {pitch_class}"],
                    prerequisites=[],
                    xp_reward=25,
                    teacher_assignable=True,
                    display_order=lesson_order,
                )
                db.add(lesson)
                db.flush()

            exercise = db.query(CurriculumExercise).filter_by(
                lesson_id=lesson.id,
                display_order=1,
            ).first()
            content = {
                "version": 1,
                "concept": {"kind": "note", "note": note, "pitch_class": pitch_class},
                "teaching_text": teaching_text,
                "rounds": {"hear": 1, "find": 5, "name": 3},
                "name_options": options,
                "stages": [
                    {"type": "listen_and_play", "replays_allowed": 3},
                    {"type": "listen_and_identify", "options": [pitch_class, "D" if pitch_class != "D" else "E", "G"]},
                    {"type": "find_and_play", "note": note},
                ],
                "input_sources": ["piano", "midi", "microphone"],
            }
            if exercise is None:
                db.add(CurriculumExercise(
                    lesson_id=lesson.id,
                    title=f"{title} Practice",
                    exercise_type="EAR_FIRST",
                    tempo_bpm=60,
                    key_signature="C Major",
                    content=content,
                    display_order=1,
                ))
            else:
                exercise.content = content

    db.commit()


if __name__ == "__main__":
    with SessionLocal() as db:
        seed_ear_course(db)
    print("Seeded ear-first course Units 1 and 2.")
