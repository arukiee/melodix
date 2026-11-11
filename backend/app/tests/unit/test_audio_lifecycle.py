import asyncio
import io
import uuid
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from fastapi import UploadFile
from fastapi import HTTPException

import app.api.audio as audio_api
import app.api.pipeline as pipeline_api


def _db_for(value):
    db = MagicMock()
    db.query.return_value.filter.return_value.order_by.return_value.all.return_value = value
    db.query.return_value.filter.return_value.first.return_value = value
    return db


def _asset(user_id, *, deleted=False, audio_id=None):
    return SimpleNamespace(
        id=audio_id or uuid.uuid4(),
        user_id=user_id,
        storage_path="audio/test/original.wav",
        format="wav",
        original_filename="test.wav",
        file_size_bytes=2048,
        validation_errors=[{"code": "DELETED"}] if deleted else None,
        is_valid=not deleted,
    )


def test_upload_rejects_content_without_a_supported_signature():
    user = SimpleNamespace(id=uuid.uuid4())
    db = MagicMock()
    file = UploadFile(io.BytesIO(b"x" * 2048), filename="audio.wav")

    with pytest.raises(HTTPException) as error:
        asyncio.run(audio_api.upload_audio(file=file, db=db, current_user=user))

    assert error.value.status_code == 415


def test_upload_rejects_oversized_content():
    user = SimpleNamespace(id=uuid.uuid4())
    db = MagicMock()
    file = UploadFile(io.BytesIO(b"x" * (audio_api.MAX_FILE_SIZE + 1)), filename="audio.wav")

    with pytest.raises(HTTPException) as error:
        asyncio.run(audio_api.upload_audio(file=file, db=db, current_user=user))

    assert error.value.status_code == 400


def test_list_audio_assets_isolates_deleted_assets():
    user_id = uuid.uuid4()
    active = _asset(user_id)
    deleted = _asset(user_id, deleted=True)
    db = _db_for([active, deleted])

    result = asyncio.run(audio_api.list_audio_assets(db=db, current_user=SimpleNamespace(id=user_id)))

    assert result == [active]


def test_stream_returns_audio_content_type(monkeypatch):
    user_id = uuid.uuid4()
    asset = _asset(user_id)
    db = _db_for(asset)
    storage = MagicMock()
    storage.download.return_value = b"audio-bytes"
    monkeypatch.setattr("app.storage.minio_service.minio_service", storage)

    response = asyncio.run(audio_api.stream_audio_asset(asset.id, db=db, current_user=SimpleNamespace(id=user_id)))

    assert response.media_type == "audio/wav"
    assert response.headers["content-length"] == str(len(b"audio-bytes"))


def test_delete_removes_object_and_marks_asset(monkeypatch):
    user_id = uuid.uuid4()
    asset = _asset(user_id)
    db = _db_for(asset)
    storage = MagicMock()
    monkeypatch.setattr("app.storage.minio_service.minio_service", storage)

    response = asyncio.run(audio_api.delete_audio_asset(asset.id, db=db, current_user=SimpleNamespace(id=user_id)))

    storage.delete.assert_called_once_with(asset.storage_path)
    assert asset.validation_errors == [{"code": "DELETED", "message": "Audio asset deleted"}]
    assert response.status_code == 204


def test_pipeline_status_hides_another_users_job():
    db = MagicMock()
    db.query.return_value.filter.return_value.first.return_value = None

    with pytest.raises(HTTPException) as error:
        asyncio.run(pipeline_api.get_pipeline_status(uuid.uuid4(), db=db, current_user=SimpleNamespace(id=uuid.uuid4())))

    assert error.value.status_code == 404


def test_unowned_asset_operations_return_not_found():
    db = MagicMock()
    db.query.return_value.filter.return_value.first.return_value = None
    user = SimpleNamespace(id=uuid.uuid4())
    asset_id = uuid.uuid4()

    for operation in (
        audio_api.get_audio_asset,
        audio_api.stream_audio_asset,
        audio_api.delete_audio_asset,
    ):
        with pytest.raises(HTTPException) as error:
            asyncio.run(operation(asset_id, db=db, current_user=user))
        assert error.value.status_code == 404