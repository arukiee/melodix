import pytest
from app.services.music_engine.importers.musicxml_importer import MusicXMLImporter
from app.services.music_engine.importers.midi_importer import MIDIImporter
from app.services.music_engine.converters.timeline_builder import TimelineBuilder
from app.services.music_engine.converters.mission_builder import MissionBuilder

from fastapi import HTTPException

def test_musicxml_importer_fallback():
    importer = MusicXMLImporter()
    with pytest.raises(HTTPException) as exc_info:
        importer.parse(b"invalid xml")
    assert exc_info.value.status_code == 400

def test_midi_importer_fallback():
    importer = MIDIImporter()
    with pytest.raises(HTTPException) as exc_info:
        importer.parse(b"invalid midi header")
    assert exc_info.value.status_code == 400

def test_timeline_builder():
    parsed = {
        "bpm": 60,
        "notes": [
            {"note": "C4", "duration": 1.0, "measure": 0},
            {"note": "E4", "duration": 2.0, "measure": 0}
        ]
    }
    events = TimelineBuilder.build_expected_events(parsed)
    assert len(events) == 2
    assert events[0].note == "C4"
    assert events[0].relative_time == 0.0
    assert events[0].duration == 1.0 # 60 BPM -> 1s
    assert events[1].note == "E4"
    assert events[1].duration == 2.0

def test_mission_builder():
    parsed = {
        "bpm": 80,
        "notes": [{"note": "G4", "duration": 1.0, "measure": 0}]
    }
    missions = MissionBuilder.generate_missions(parsed)
    assert len(missions) == 3
    assert missions[0]["type"] == "listen"
    assert missions[1]["type"] == "right_hand"
    assert missions[2]["type"] == "both_hands"


def test_original_two_lanterns_preserves_tempo_hands_onsets_and_held_chords():
    from pathlib import Path
    from app.api.import_song import _run_pipeline
    from app.models.song import Song
    from app.services.music_engine.practice_session_service import _get_song_notes
    from app.services.music_engine.structure import MusicStructureEngine
    from app.services.music_engine.curriculum import LearningPlanGenerator
    from unittest.mock import MagicMock

    # Original four-beat score. C4 belongs to the left hand in the second chord.
    fixture = Path(__file__).parents[1] / "fixtures" / "Two Lanterns.mid"
    score, _, chords, timeline, missions, _ = _run_pipeline(fixture.read_bytes(), fixture.name)
    assert (score["title"], score["bpm"]) == ("Two Lanterns", 100)
    assert [c["detected_chord"] for c in chords] == ["C Major Triad", "F Major Triad"]
    assert [event.relative_time for event in timeline] == pytest.approx([0]*4 + [0.6] + [1.2]*4 + [1.8])
    assert missions[1]["expectedNotes"] == ["E4", "G4", "A4", "F4"]
    db = MagicMock()
    db.query.return_value.filter.return_value.order_by.return_value.first.return_value = None
    notes = _get_song_notes(db, Song(missions=missions, bpm=100))
    levels = LearningPlanGenerator.generate_curriculum(MusicStructureEngine.analyze_structure(notes, 100), 100)["levels"]
    right = [(0, 64), (1, 67), (2, 69), (3, 65)]
    left = [(0, 48), (0, 52), (0, 55), (2, 53), (2, 57), (2, 60)]
    for i, expected in enumerate([right, right, left, sorted(right + left), sorted(right + left)]):
        mission = levels[i]["missions"][-1]
        events = mission["expectedEvents"]
        assert [(round(e["beat"], 6), e["midi"]) for e in events] == expected
        for event in events:
            is_left = event["midi"] <= 60
            assert event["hand"] == ("left" if is_left else "right")
            assert event["duration"] == pytest.approx((2 if is_left else 1) * 60 / mission["bpm"])


def test_empty_midi_never_generates_fake_scale():
    from io import BytesIO
    import pretty_midi
    data = BytesIO()
    pretty_midi.PrettyMIDI().write(data)
    with pytest.raises(HTTPException, match="no playable notes"):
        MIDIImporter().parse(data.getvalue())


def test_library_phrase_references_preserve_rests_ranges_and_long_scores():
    from pathlib import Path

    fixtures = Path(__file__).parents[1] / "fixtures"
    score = MIDIImporter().parse((fixtures / "Range Steps.mid").read_bytes())
    notes = score["notes"]
    assert score["bpm"] == 120
    assert [n["midi"] for n in notes] == [60, 62, 60, 61, 63, 66, 68, 70, 84, 85, 86, 87, 88, 89, 90, 91, 36, 96]
    assert [n["beat"] for n in notes] == [*range(17), 16]
    assert [n["duration"] for n in notes] == [1, 0.5] + [1] * 16
    long = MIDIImporter().parse((fixtures / "Lantern Road.mid").read_bytes())
    assert long["bpm"] == 96
    assert len(MissionBuilder.generate_missions(long)[-1]["timedNotes"]) == 192
