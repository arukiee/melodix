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
