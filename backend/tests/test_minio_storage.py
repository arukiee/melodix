import io
import os
import uuid
from urllib.error import HTTPError
from urllib.request import urlopen

import pytest
from minio.error import S3Error


def test_minio_crud_lifecycle():
    if os.getenv("RUN_LOCAL_MINIO") != "1":
        pytest.skip("Requires a disposable loopback MinIO bucket")
    from app.config.minio import MinIOSettings

    settings = MinIOSettings()
    assert settings.endpoint.startswith("http://127.0.0.1:") and not settings.secure
    assert settings.required and settings.bucket_name.startswith("mx-test-")
    from app.storage.minio_service import StorageService, minio_service

    assert isinstance(minio_service, StorageService)
    name = f"assignment-submissions/{uuid.uuid4()}/test"
    payload = b"private test"
    minio_service.upload(name, io.BytesIO(payload), len(payload))
    try:
        assert StorageService().download(name) == payload
        for suffix in ("", "/" + name):
            with pytest.raises(HTTPError) as denied:
                urlopen(f"{settings.endpoint}/{settings.bucket_name}{suffix}", timeout=3)
            assert denied.value.code == 403
    finally:
        minio_service.delete(name)
    with pytest.raises(S3Error) as missing:
        minio_service.download(name)
    assert missing.value.code == "NoSuchKey"
