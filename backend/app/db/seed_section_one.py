"""Seed Section 1 using the existing JSON curriculum tables."""
import json
import os
import sys
from pathlib import Path

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

from app.core.database import SessionLocal
from app.models.curriculum import CurriculumExercise, CurriculumLesson, CurriculumModule, CurriculumSong, CurriculumUnit, LearningPath


SEED = json.loads(Path(__file__).with_name("section_one_seed.json").read_text())
UNITS = [(item["title"], item["concept"]["kind"], item["concept"]["value"], item["song"]) for item in SEED["units"]]
NOTE_NAMES = {60: "C4", 62: "D4", 64: "E4", 65: "F4", 67: "G4", 69: "A4", 71: "B4", 72: "C5"}


def upsert_exercise(db, lesson, order, title, kind, payload):
    exercise = db.query(CurriculumExercise).filter_by(lesson_id=lesson.id, display_order=order).first()
    if exercise is None:
        exercise = CurriculumExercise(lesson_id=lesson.id, display_order=order, title=title)
        db.add(exercise)
    exercise.title = title
    exercise.exercise_type = kind
    exercise.tempo_bpm = 100
    exercise.content = {"version": 1, "concept": {"kind": kind, **payload}}
    return exercise


def seed_section_one(db, *, only_unit=None):
    path = db.query(LearningPath).filter_by(slug=SEED["course"]["slug"]).first()
    if path is None:
        path = LearningPath(title=SEED["course"]["title"], slug=SEED["course"]["slug"],
                            description=SEED["course"]["description"], target_role="STUDENT",
                            display_order=1, is_published=True)
        db.add(path)
        db.flush()
    section = db.query(CurriculumModule).filter_by(slug=SEED["section"]["slug"]).first()
    if section is None:
        section = CurriculumModule(path_id=path.id, title=SEED["section"]["title"], slug=SEED["section"]["slug"],
                                   description="Note and rhythm foundations.", display_order=1,
                                   is_unlocked_by_default=True)
        db.add(section)
        db.flush()

    introduced_notes = []
    introduced_beats = [1]
    for order, (label, concept_type, concept_value, song_sequence) in enumerate(UNITS, 1):
        if concept_type == "note":
            introduced_notes.append(concept_value)
        elif concept_type == "half":
            introduced_beats.append(2)
        elif concept_type == "eighth":
            introduced_beats.append(.5)

        if only_unit is not None and order != only_unit:
            continue
        spec = SEED["units"][order - 1]
        bpm = spec.get("bpm", 100)
        unit_slug = f"{SEED['section']['slug']}-unit-{order}"
        unit = db.query(CurriculumUnit).filter_by(slug=unit_slug).first()
        if unit is None:
            unit = CurriculumUnit(module_id=section.id, slug=unit_slug, display_order=order, title=f"Unit {order}: {label}")
            db.add(unit)
            db.flush()
        drill_slug = f"s1-u{order}-drills"
        drill_lesson = db.query(CurriculumLesson).filter_by(slug=drill_slug).first()
        if drill_lesson is None:
            drill_lesson = CurriculumLesson(unit_id=unit.id, slug=drill_slug, title=f"{label}: drills", display_order=1,
                                           learning_goal=f"Practice {label}.", estimated_time=3, difficulty="BEGINNER", xp_reward=10, lesson_type="drill")
            db.add(drill_lesson)
            db.flush()
        drill_lesson.lesson_type = "drill"
        if "activities" in spec:
            unit.title = f"Unit {order}: {label}"
            drill_lesson.title = spec["drills"]
            drill_lesson.learning_goal = f"Find, hear and read the notes of {label}."
        drill_payload = {"target_note": NOTE_NAMES.get(concept_value), "target_midi": concept_value if concept_type == "note" else None,
                         "concept": concept_type, "target_beats": concept_value if concept_type != "note" else None,
                         "staff_note": NOTE_NAMES.get(concept_value)}
        kinds = ["locate_note", "note_match", "create_note"] if concept_type == "note" else ["rhythm_tap"] * 3
        if concept_type == "note" and len(introduced_notes) >= 3:
            kinds.append("pitch_order")
        if order >= 4:
            kinds.append("ear_identify")
        for exercise_order, kind in enumerate(kinds, 1):
            payload = dict(drill_payload)
            if kind == "ear_identify":
                payload.update(SEED["units"][order - 1]["ear_identify"])
                payload["target_midi"] = next(midi for midi, note in NOTE_NAMES.items() if note == payload["correct_note"])
                payload["target_note"] = payload["correct_note"]
            elif kind == "note_match":
                if concept_value == 72:
                    payload["show_octave"] = True
                distractors = [m for m in introduced_notes if m != concept_value]
                distractors += [concept_value - 12, concept_value + 12, concept_value - 24, concept_value + 24]
                payload["options"] = list(dict.fromkeys([concept_value] + distractors))[:4]
            elif kind == "pitch_order":
                payload["notes"] = sorted(introduced_notes[-4:])
            elif kind == "rhythm_tap":
                base = concept_value if concept_type in {"quarter", "half", "eighth"} else introduced_beats[-1]
                pattern = [base, base, base]
                if concept_type == "rest":
                    pattern = spec["tap_patterns"][exercise_order - 1]
                payload.update({"pattern_beats": pattern, "bpm": bpm, "tolerance_ms": 100})
                if "count_in" in spec:
                    payload["count_in"] = spec["count_in"]
            drill = upsert_exercise(db, drill_lesson, exercise_order, f"{label} drill {exercise_order}", kind, payload)
            if kind == "rhythm_tap":
                drill.tempo_bpm = bpm

        song_slug = f"s1-u{order}-song"
        song_lesson = db.query(CurriculumLesson).filter_by(slug=song_slug).first()
        if song_lesson is None:
            song_lesson = CurriculumLesson(unit_id=unit.id, slug=song_slug, title=f"Unit {order} song: {label}", display_order=2,
                                           learning_goal=f"Play a short song using {label}.", estimated_time=3, difficulty="BEGINNER", xp_reward=20, lesson_type="song")
            db.add(song_lesson)
            db.flush()
        song_lesson.lesson_type = "song"
        beat_ms = 60000 / bpm
        elapsed = 0.0
        golden = []
        for midi, beats in song_sequence:
            if midi is not None:
                golden.append({"midi": midi, "start_ms": round(elapsed), "duration_ms": round(beat_ms * beats)})
            elapsed += beat_ms * beats
        song = db.query(CurriculumSong).filter_by(lesson_id=song_lesson.id).first()
        if song is None:
            song = CurriculumSong(lesson_id=song_lesson.id, title=f"{label} song", bpm=bpm,
                                 time_signature={"numerator": 4, "denominator": 4}, golden_midi=golden)
            db.add(song)
            db.flush()
        else:
            song.title, song.bpm, song.golden_midi = f"{label} song", bpm, golden
        song_payload = {"song_id": str(song.id), "golden_midi": golden}
        if "activities" in spec:
            song.title = label
            song_lesson.title = f"Play {label}"
            song_lesson.learning_goal = f"Practice each phrase, then play {label}."
            song_payload["phrases"] = spec["phrases"]
            if "echo_phrases" in spec:
                song_payload["echo_phrases"] = spec["echo_phrases"]
            first = drill_lesson.exercises[0]
            first.content = {"version": 1, "concept": {**first.content["concept"],
                "song_title": label, "activities": spec["activities"], "phrases": spec["phrases"], "golden_midi": golden, "bpm": bpm}}
        song_exercise = upsert_exercise(db, song_lesson, 1, song.title, "song", song_payload)
        song_exercise.tempo_bpm = bpm
    db.commit()


if __name__ == "__main__":
    with SessionLocal() as session:
        seed_section_one(session)
    print(f"Seeded Section 1 with {len(UNITS)} units and {len(UNITS)} songs.")
