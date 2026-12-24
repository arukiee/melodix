"""MinIO storage service abstraction.

Provides a thin wrapper around the official ``minio`` Python client to
handle bucket creation and basic CRUD operations needed by the application.

The shared client is initialized at module import.
"""

from __future__ import annotations

import logging
from typing import BinaryIO

from minio import Minio
from minio.error import S3Error

from ..config.minio import MinIOSettings


class StorageService:
    """Simple wrapper around MinIO client.

    The service ensures the configured bucket exists on instantiation and
    exposes ``upload``, ``download`` and ``delete`` methods used by the test
    suite and the application code.
    """

    def __init__(self, settings: MinIOSettings | None = None) -> None:
        self.settings = settings or MinIOSettings()

        # Initialise MinIO client
        self.client = Minio(
            endpoint=self.settings.endpoint.replace("http://", "").replace("https://", ""),
            access_key=self.settings.access_key,
            secret_key=self.settings.secret_key,
            secure=self.settings.secure,
        )

        # Ensure bucket exists – create if missing
        try:
            if not self.client.bucket_exists(self.settings.bucket_name):
                self.client.make_bucket(self.settings.bucket_name)
                logging.info("Created MinIO bucket %s", self.settings.bucket_name)
            else:
                logging.debug("MinIO bucket %s already exists", self.settings.bucket_name)
        except S3Error as exc:
            logging.error("Failed to ensure MinIO bucket %s: %s", self.settings.bucket_name, exc)
            raise

    def is_private(self) -> bool:
        if not self.client.bucket_exists(self.settings.bucket_name):
            return False
        try:
            self.client.get_bucket_policy(self.settings.bucket_name)
        except S3Error as exc:
            return exc.code == "NoSuchBucketPolicy"
        return False

    def _object_path(self, object_name: str) -> str:
        """Return the full object path within the bucket.

        Currently we store objects directly under the bucket without any
        sub‑folders, but this helper keeps the API flexible for future
        extensions.
        """
        return object_name

    def upload(self, object_name: str, data: BinaryIO, size: int) -> None:
        """Upload ``data`` to ``object_name``.

        Args:
            object_name: Name of the object in the bucket.
            data: A binary stream (e.g. ``io.BytesIO``).
            size: Size of the data in bytes.
        """
        try:
            self.client.put_object(
                bucket_name=self.settings.bucket_name,
                object_name=self._object_path(object_name),
                data=data,
                length=size,
                content_type="application/octet-stream",
            )
            logging.info("Uploaded object %s to bucket %s", object_name, self.settings.bucket_name)
        except S3Error as exc:
            logging.error("MinIO upload failed for %s: %s", object_name, exc)
            raise

    def download(self, object_name: str) -> bytes:
        """Download the object and return its bytes.

        Raises:
            Exception: If the object does not exist or a network error occurs.
        """
        try:
            response = self.client.get_object(
                bucket_name=self.settings.bucket_name,
                object_name=self._object_path(object_name),
            )
            try:
                data = response.read()
            finally:
                response.close()
                response.release_conn()
            logging.info("Downloaded object %s from bucket %s", object_name, self.settings.bucket_name)
            return data
        except S3Error as exc:
            logging.error("MinIO download failed for %s: %s", object_name, exc)
            raise

    def delete(self, object_name: str) -> None:
        """Delete the specified object.

        If the object does not exist ``minio`` raises ``S3Error``; we let the
        exception propagate so callers can handle it as appropriate.
        """
        try:
            self.client.remove_object(
                bucket_name=self.settings.bucket_name,
                object_name=self._object_path(object_name),
            )
            logging.info("Deleted object %s from bucket %s", object_name, self.settings.bucket_name)
        except S3Error as exc:
            logging.error("MinIO delete failed for %s: %s", object_name, exc)
            raise

    def upload_bytes(self, object_name: str, data: bytes, content_type: str = "application/octet-stream") -> None:
        """Upload raw bytes to ``object_name``.

        Convenience wrapper around ``upload`` that accepts bytes directly.
        Used by the audio pipeline for storing files and artifacts.
        """
        import io
        stream = io.BytesIO(data)
        try:
            self.client.put_object(
                bucket_name=self.settings.bucket_name,
                object_name=self._object_path(object_name),
                data=stream,
                length=len(data),
                content_type=content_type,
            )
            logging.info("Uploaded %d bytes to %s", len(data), object_name)
        except S3Error as exc:
            logging.error("MinIO upload_bytes failed for %s: %s", object_name, exc)
            raise

    def download_bytes(self, object_name: str) -> bytes | None:
        """Download the object and return its raw bytes.

        Returns None if the object does not exist.
        """
        try:
            return self.download(object_name)
        except Exception:
            return None

    def upload_file(self, object_name: str, file_path: str, content_type: str = "application/octet-stream") -> None:
        """Upload a local file to MinIO.

        Used by the transcription pipeline to store generated artifacts
        (raw MIDI, model outputs, note events CSVs).
        """
        try:
            self.client.fput_object(
                bucket_name=self.settings.bucket_name,
                object_name=self._object_path(object_name),
                file_path=file_path,
                content_type=content_type,
            )
            logging.info("Uploaded file %s to %s", file_path, object_name)
        except S3Error as exc:
            logging.error("MinIO upload_file failed for %s: %s", object_name, exc)
            raise


class LocalStorageService:
    """Same calls as StorageService, kept in a folder on disk; used when MinIO is not running."""

    def __init__(self, root: str | None = None) -> None:
        import os
        from pathlib import Path
        self.root = Path(root or os.getenv("LOCAL_STORAGE_DIR") or Path(__file__).resolve().parents[2] / "storage_data").resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def _path(self, object_name: str):
        path = (self.root / object_name).resolve()
        if self.root not in path.parents:  # object names must stay inside the storage folder
            raise ValueError(f"Invalid object name: {object_name}")
        return path

    def upload_bytes(self, object_name: str, data: bytes, content_type: str = "application/octet-stream") -> None:
        path = self._path(object_name)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

    def upload(self, object_name: str, data: BinaryIO, size: int) -> None:
        self.upload_bytes(object_name, data.read(size))

    def upload_file(self, object_name: str, file_path: str, content_type: str = "application/octet-stream") -> None:
        with open(file_path, "rb") as handle:
            self.upload_bytes(object_name, handle.read())

    def download(self, object_name: str) -> bytes:
        return self._path(object_name).read_bytes()

    def download_bytes(self, object_name: str) -> bytes | None:
        try:
            return self.download(object_name)
        except (OSError, ValueError):
            return None

    def delete(self, object_name: str) -> None:
        self._path(object_name).unlink()


def _storage():
    settings = MinIOSettings()
    try:
        return StorageService(settings)
    except Exception:
        if settings.required:
            logging.error("MinIO unavailable. Storage disabled until the backend restarts.")
            return None
        logging.warning("MinIO not available; storing files on local disk instead")
        return LocalStorageService()


minio_service = _storage()
