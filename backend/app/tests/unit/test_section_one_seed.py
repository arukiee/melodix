import re

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.database import Base
from app.db.seed_section_one import seed_section_one
from app.models.curriculum import LearningPath


def note_midi(note):
    match = re.fullmatch(r"([A-G])([#b]?)(-?\d+)", note)
    assert match, f"invalid pitch name: {note}"
    semitones = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
    pitch = semitones[match[1]] + (1 if match[2] == "#" else -1 if match[2] == "b" else 0)
    return (int(match[3]) + 1) * 12 + pitch


def test_seed_creates_ten_units_songs_and_only_prior_or_current_concepts():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
    seed_section_one(db)
    seed_section_one(db)
    path = db.query(LearningPath).filter_by(slug="section-one-foundations").one()
    units = path.modules[0].units
    assert len(units) == 10
    assert sum(lesson.song is not None for unit in units for lesson in unit.lessons) == 10
    notes, beats = set(), {1}
    for unit in units:
        concept_lesson, song_lesson = unit.lessons
        drills = concept_lesson.exercises
        assert 3 <= len(drills) <= 5
        concept = drills[0].content["concept"]
        if concept["concept"] == "note":
            notes.add(concept["target_midi"])
        elif concept["concept"] == "half":
            beats.add(2)
        elif concept["concept"] == "eighth":
            beats.add(0.5)
        elif concept["concept"] == "rest":
            beats.add(1)
        for event in song_lesson.song.golden_midi:
            assert event["midi"] in notes
            assert event["duration_ms"] / 600 in beats
    introduced_pitches, heard_pitches, ear_units = set(), set(), set()
    ear_payloads, introduced_by_unit, heard_by_unit = {}, {}, {}
    for index, unit in enumerate(units, 1):
        concept = unit.lessons[0].exercises[0].content["concept"]
        if concept["concept"] == "note":
            introduced_pitches.add(concept["target_midi"])
        heard_pitches.update(note["midi"] for note in unit.lessons[1].song.golden_midi)
        introduced_by_unit[index] = set(introduced_pitches)
        heard_by_unit[index] = set(heard_pitches)
        for exercise in (exercise for lesson in unit.lessons for exercise in lesson.exercises):
            if exercise.exercise_type != "ear_identify":
                continue
            ear_units.add(index)
            payload = exercise.content["concept"]
            ear_payloads[index] = payload
            options = payload["options"]
            assert len(options) >= 2
            assert len({option.casefold() for option in options}) == len(options)
            assert payload["correct_note"] in options
            option_pitches = [note_midi(option) for option in options]
            assert len(set(option_pitches)) == len(option_pitches), "options must not be enharmonic equivalents"
            assert set(option_pitches) <= introduced_pitches, "options must have been introduced by this unit"
            assert set(option_pitches) <= heard_pitches, "options must occur in songs through this unit"
    assert ear_units == set(range(4, 11))
    for index in (4, 8, 9):
        options = ear_payloads[index]["options"]
        pitches = [note_midi(option) for option in options]
        assert len(pitches) >= 2 and len(set(pitches)) == len(pitches)
        assert set(pitches) <= introduced_by_unit[index]
        assert set(pitches) <= heard_by_unit[index]
    db.close()
