import io

import pytest

from app.storage.minio_service import LocalStorageService


def test_local_storage_round_trip(tmp_path):
    store = LocalStorageService(str(tmp_path))
    store.upload_bytes("assignment-submissions/a/b", b"audio", "audio/webm")
    assert store.download_bytes("assignment-submissions/a/b") == b"audio"
    store.upload("x", io.BytesIO(b"12345"), 3)
    assert store.download("x") == b"123"
    store.delete("assignment-submissions/a/b")
    assert store.download_bytes("assignment-submissions/a/b") is None


def test_local_storage_rejects_paths_outside_root(tmp_path):
    store = LocalStorageService(str(tmp_path / "root"))
    with pytest.raises(ValueError):
        store.upload_bytes("../escape", b"x")
    assert store.download_bytes("../../etc/passwd") is None


def test_required_minio_never_falls_back(monkeypatch, tmp_path):
    import importlib
    storage = importlib.import_module("app.storage.minio_service")
    monkeypatch.setenv("LOCAL_STORAGE_DIR", str(tmp_path / "fallback"))
    monkeypatch.setenv("MINIO_REQUIRED", "true")
    def offline(*args, **kwargs):
        raise ConnectionError()
    monkeypatch.setattr(storage, "Minio", offline)
    assert storage._storage() is None
    assert not (tmp_path / "fallback").exists()
    monkeypatch.setenv("MINIO_REQUIRED", "false")
    assert isinstance(storage._storage(), LocalStorageService)
