from __future__ import annotations

import asyncio
import io
import time
import uuid

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from starlette.datastructures import Headers, UploadFile

import app.models  # Registers the complete metadata before create_all.
import app.api.import_jobs as jobs
import app.api.import_song as import_song
import app.core.database as database
from app.core.database import Base
from app.models.user import User
from app.schemas.import_schema import ImportCommitResponse

WAV = b"RIFF\x00\x00\x00\x00WAVEfmt " + b"\x00" * 64


@pytest.fixture
def owner(monkeypatch):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    monkeypatch.setattr(database, "SessionLocal", sessionmaker(bind=engine, expire_on_commit=False))
    db = database.SessionLocal()
    user = User(id=uuid.uuid4(), email="maker@example.test", full_name="Maker")
    other = User(id=uuid.uuid4(), email="other@example.test", full_name="Other")
    db.add_all([user, other])
    db.commit()
    jobs._jobs.clear()
    return user, other


def upload(content=WAV, name="song.wav"):
    return UploadFile(file=io.BytesIO(content), filename=name, headers=Headers({"content-type": "audio/wav"}))


def wait(job_id, user):
    for _ in range(200):
        state = jobs.get_conversion(job_id, user)
        if state["status"] in ("completed", "failed"):
            return state
        time.sleep(0.02)
    raise AssertionError("conversion did not finish")


def test_upload_returns_at_once_and_the_job_reports_the_new_song(owner, monkeypatch):
    user, other = owner
    seen = {}

    async def fake_import(piano=False, file=None, db=None, current_user=None):
        seen.update(piano=piano, name=file.filename, user=current_user.id, size=len(await file.read()))
        return ImportCommitResponse(success=True, song_id="song-1", message="ok")

    monkeypatch.setattr(import_song, "import_audio", fake_import)
    started = asyncio.run(jobs.start_conversion(piano=True, file=upload(), current_user=user))
    assert started["status"] in ("queued", "converting")
    done = wait(started["job_id"], user)
    assert (done["status"], done["song_id"]) == ("completed", "song-1")
    assert seen == {"piano": True, "name": "song.wav", "user": user.id, "size": len(WAV)}
    assert [j["job_id"] for j in jobs.list_conversions(user)] == [started["job_id"]]
    assert jobs.list_conversions(other) == []
    with pytest.raises(HTTPException) as error:
        jobs.get_conversion(started["job_id"], other)
    assert error.value.status_code == 404


def test_import_errors_become_the_job_error_and_bad_files_are_refused_up_front(owner, monkeypatch):
    user, _ = owner

    async def no_melody(**_):
        raise HTTPException(status_code=422, detail="No playable melody was found in this recording.")

    monkeypatch.setattr(import_song, "import_audio", no_melody)
    started = asyncio.run(jobs.start_conversion(file=upload(), current_user=user))
    assert wait(started["job_id"], user)["error"] == "No playable melody was found in this recording."
    with pytest.raises(HTTPException) as error:
        asyncio.run(jobs.start_conversion(file=upload(b"not audio", "x.mp3"), current_user=user))
    assert error.value.status_code == 415
