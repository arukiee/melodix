import re

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.database import Base
from app.db.seed_section_one import SEED, seed_section_one
from app.models.curriculum import LearningPath


def note_midi(note):
    match = re.fullmatch(r"([A-G])([#b]?)(-?\d+)", note)
    assert match, f"invalid pitch name: {note}"
    semitones = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
    pitch = semitones[match[1]] + (1 if match[2] == "#" else -1 if match[2] == "b" else 0)
    return (int(match[3]) + 1) * 12 + pitch


def test_seed_creates_twenty_five_units_songs_and_only_prior_or_current_concepts():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
    seed_section_one(db)
    seed_section_one(db)
    path = db.query(LearningPath).filter_by(slug="section-one-foundations").one()
    units = path.modules[0].units
    assert len(units) == 25
    assert sum(lesson.song is not None for unit in units for lesson in unit.lessons) == 25
    beats = set()
    new_lengths = {1: {0.5, 1, 2}, 2: {4}, 5: {1.5}, 8: {3}}
    introduced_pitches, heard_pitches, ear_units = set(), set(), set()
    ear_payloads, introduced_by_unit, heard_by_unit = {}, {}, {}
    for index, unit in enumerate(units, 1):
        drills, song_lesson = unit.lessons
        assert 3 <= len(drills.exercises) <= 5
        concept = drills.exercises[0].content["concept"]
        spec = SEED["units"][index - 1]
        play = song_lesson.exercises[0]
        song = play.content["concept"]
        assert concept["song_title"] == song_lesson.song.title == spec["title"]
        assert concept["bpm"] == play.tempo_bpm == song_lesson.song.bpm == spec["bpm"]
        assert concept["phrases"] == song["phrases"] == spec["phrases"]
        assert song.get("echo_phrases", []) == spec.get("echo_phrases", [])
        expected, beat = [], 0
        for midi, length in spec["song"]:
            assert length > 0
            if midi is not None:
                expected.append({"midi": midi, "start_ms": round(beat * 60000 / spec["bpm"]),
                                 "duration_ms": round(length * 60000 / spec["bpm"])})
            beat += length
        assert concept["golden_midi"] == song["golden_midi"] == song_lesson.song.golden_midi == expected
        assert min(song["phrases"]) > 0 and sum(song["phrases"]) == len(expected)
        for activity in concept["activities"]:
            introduced_pitches.update(activity.get("keys", []))
        beats.update(new_lengths.get(index, set()))
        for event in song_lesson.song.golden_midi:
            assert event["midi"] in introduced_pitches
            assert event["duration_ms"] * song_lesson.song.bpm / 60000 in beats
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
    assert ear_units == set(range(4, len(units) + 1))
    for index in (4, 8, 9):
        options = ear_payloads[index]["options"]
        pitches = [note_midi(option) for option in options]
        assert len(pitches) >= 2 and len(set(pitches)) == len(pitches)
        assert set(pitches) <= introduced_by_unit[index]
        assert set(pitches) <= heard_by_unit[index]
    db.close()
