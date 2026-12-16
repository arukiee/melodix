import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.api.songs import autocomplete_catalog, delete_song, get_song, list_songs, update_song
from app.core.database import Base
from app.models.song import Song
from app.models.user import User
from app.schemas.song import SongUpdate


@pytest.fixture
def catalog():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        owner = User(email="owner@example.com", full_name="Owner", role="STUDENT")
        other = User(email="other@example.com", full_name="Other", role="TEACHER")
        db.add_all([owner, other])
        db.flush()
        songs = {
            "public": Song(title="Ode to Joy", source_type="MIDI", is_public=True),
            "private": Song(title="Ode to My Upload", source_type="MIDI", is_public=False, created_by=owner.id),
            "raw_import": Song(title="Ode Official Video", source_type=None, is_public=True),
        }
        db.add_all(songs.values())
        db.commit()
        yield db, owner, other, songs


def titles(db, user):
    return {song["title"] for song in list_songs(q=None, genre=None, difficulty=None, mood=None, tempo=None,
                                                  language=None, skill=None, db=db, current_user=user)}


def test_private_songs_are_listed_only_for_their_owner_and_raw_imports_never(catalog):
    db, owner, other, songs = catalog
    assert titles(db, owner) == {"Ode to Joy", "Ode to My Upload"}
    assert titles(db, other) == titles(db, None) == {"Ode to Joy"}
    assert {item["title"] for item in autocomplete_catalog(db, "Ode", limit=8)} == {"Ode to Joy"}


def test_private_song_detail_and_writes_are_refused_to_others(catalog):
    db, owner, other, songs = catalog
    assert get_song(songs["private"].id, db, owner)["title"] == "Ode to My Upload"
    for user in (other, None):
        with pytest.raises(HTTPException) as hidden:
            get_song(songs["private"].id, db, user)
        assert hidden.value.status_code == 404
    for write in (lambda: update_song(songs["public"].id, SongUpdate(title="Hacked"), db, other),
                  lambda: delete_song(songs["public"].id, db, other)):
        with pytest.raises(HTTPException) as refused:
            write()
        assert refused.value.status_code == 404
    assert db.get(Song, songs["public"].id).title == "Ode to Joy"
