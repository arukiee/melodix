from app.db.seed_notes import SONG_DEFINITIONS, midi_to_name
from app.models.song import Song
from app.services.music_engine.practice_session_service import _get_song_notes


class _EmptyQuery:
    def filter(self, *args, **kwargs):
        return self

    def order_by(self, *args, **kwargs):
        return self

    def first(self):
        return None


class _EmptyDatabase:
    def query(self, *args, **kwargs):
        return _EmptyQuery()


def test_seeded_library_contains_unique_song_specific_melodies():
    titles = [song["title"] for song in SONG_DEFINITIONS]
    melodies = [tuple(song["notes"]) for song in SONG_DEFINITIONS]

    assert len(titles) == 9
    assert len(set(titles)) == len(titles)
    assert "Happy Birthday" in titles
    assert "Twinkle Twinkle Little Star" in titles
    assert melodies[titles.index("Happy Birthday")] != melodies[titles.index("Twinkle Twinkle Little Star")]
    assert all(midi_to_name(note).endswith(("3", "4", "5")) for melody in melodies for note in melody)


def test_catalog_song_without_notes_does_not_receive_dummy_twinkle_notes():
    song = Song(title="Uploaded Song", bpm=100, missions=[])

    assert _get_song_notes(_EmptyDatabase(), song) == []


def test_exact_library_search_keeps_song_id_and_excludes_private_uploads():
    import asyncio
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from app.api.songs import search_songs
    from app.core.database import Base

    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        seed = Song(title="Ode to Joy", is_public=True)
        db.add_all([seed, Song(title="Ode to Joy", is_public=False)])
        db.commit()
        result, = asyncio.run(search_songs("ode to joy", limit=10, db=db))
        assert (result.id, result.provider) == (str(seed.id), "Local Library")


def test_jingle_bells_keeps_long_notes_at_each_selected_tempo():
    from app.db.seed_notes import seed_timeline
    from app.services.music_engine.curriculum import LearningPlanGenerator
    from types import SimpleNamespace

    score = next(s for s in SONG_DEFINITIONS if s["title"] == "Jingle Bells")
    notes = [SimpleNamespace(note_name=midi_to_name(pitch), midi_number=pitch, start_time=start,
                             duration=duration, hand="RIGHT")
             for pitch, (start, duration, _) in zip(score["notes"], seed_timeline(score))]
    levels = LearningPlanGenerator.generate_curriculum(
        [{"display_label": "Intro", "start_time": 0, "notes": notes}], score["bpm"])["levels"]
    assert len(levels[0]["missions"][0]["expectedEvents"]) == 6
    for mission in levels[1]["missions"][-2:]:
        events = mission["expectedEvents"]
        # The chorus's first line: "Jin-gle bells, jin-gle bells, jin-gle all the way".
        assert [n["beat"] for n in events[:11]] == [0, 1, 2, 4, 5, 6, 8, 9, 10, 11.5, 12]
        assert [round(n["duration"] * mission["bpm"] / 60, 5) for n in events[:11]] == [1,1,2,1,1,2,1,1,1.5,0.5,4]


def test_catalog_identity_requires_an_exact_unique_arrangement():
    import asyncio
    import pytest
    from fastapi import HTTPException
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from app.api.songs import SpotifySelectRequest, select_spotify_track, search_songs
    from app.core.database import Base
    from app.db.seed_notes import seed_timeline
    from app.services.music_engine.practice_session_service import arrangement_status

    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    seed = next(s for s in SONG_DEFINITIONS if s["title"] == "Jingle Bells")
    events = [dict(note=midi_to_name(p), midi=p, hand="RIGHT", beat=b, duration=d)
              for p, (_, _, b), d in zip(seed["notes"], seed_timeline(seed), seed["beats"])]
    def song(artist, notes):
        return Song(title=seed["title"], artist=artist, is_public=True, bpm=seed["bpm"],
                    missions=[{"timedNotes": notes}])
    with Session(engine) as db:
        good = song(seed["artist"], events)
        other = song("Someone Else", events)
        shifted = song(seed["artist"], [dict(events[0], duration=3), *events[1:]])
        db.add_all([good, other, shifted])
        db.commit()
        assert arrangement_status(db, other) == arrangement_status(db, shifted) == "unverified"
        assert arrangement_status(db, song(seed["artist"], [])) == "unavailable"
        results = asyncio.run(search_songs("Jingle Bells Traditional", limit=10, db=db))
        assert {r.id for r in results} == {str(good.id), str(shifted.id)}
        request = SpotifySelectRequest(title=seed["title"], artist=seed["artist"])
        assert asyncio.run(select_spotify_track(request, db, None)).song_id == str(good.id)
        db.add(song(seed["artist"], events))
        db.commit()
        for artist in ("Traditional", "Someone Else", "%"):
            with pytest.raises(HTTPException) as error:
                asyncio.run(select_spotify_track(request.model_copy(update={"artist": artist}), db, None))
            assert error.value.status_code == 422


def test_seeded_songs_are_whole_tunes_with_held_notes():
    from app.db.seed_notes import bar_position, seed_timeline
    songs = {s["title"]: s for s in SONG_DEFINITIONS}
    assert all(len(s["notes"]) == len(s["beats"]) for s in SONG_DEFINITIONS)
    twinkle = songs["Twinkle Twinkle Little Star"]
    assert len(twinkle["notes"]) == 42 and sum(twinkle["beats"]) == 48
    assert twinkle["notes"][-7:] == twinkle["notes"][7:14]  # ends on "how I wonder what you are"
    # At 80 BPM a beat is 0.75 s: "star" starts on beat 6 and is held for two beats.
    start, length, beat = list(seed_timeline(twinkle))[6]
    assert (start, length, beat) == (4.5, 1.5, 6)
    birthday = songs["Happy Birthday"]
    assert len(birthday["notes"]) == 25 and sum(birthday["beats"]) == 1 + 8 * 3  # pickup + eight 3/4 bars
    timeline = list(seed_timeline(birthday))
    assert [round(t[1], 2) for t in timeline[:2]] == [0.45, 0.15]  # dotted "Hap-py" at 100 BPM
    assert bar_position(birthday, 0) == (0, 3.0) and bar_position(birthday, 1) == (1, 1.0)
