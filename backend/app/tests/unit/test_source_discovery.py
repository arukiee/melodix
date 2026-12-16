"""
Unit tests for SourceDiscoveryService.

Tests:
  - BitMidi discovery success (matching MIDI fills song.missions, YouTube skipped).
  - BitMidi has no matching title, falls back to a yt-dlp download that is
    transcribed in the request (subprocess and transcription mocked).
"""

from __future__ import annotations

import os
import uuid
import pytest
import tempfile
from unittest.mock import MagicMock, AsyncMock, patch
from pathlib import Path

from app.models.song import Song
from app.models.audio_asset import AudioAsset
from app.models.processing_job import ProcessingJob
from app.services.orchestrator.source_discovery import SourceDiscoveryService


class DummySearchResult:
    def __init__(self, item_id: str, title: str):
        self.id = item_id
        self.title = title
        self.provider = "BitMidi"


@pytest.mark.anyio
async def test_discover_and_analyze_bitmidi_success():
    """Verify that if BitMidi returns a result, we download it and skip YouTube."""
    db_mock = MagicMock()
    # No existing assets
    db_mock.query.return_value.filter.return_value.first.return_value = None

    user_id = uuid.uuid4()
    song = Song(
        id=uuid.uuid4(),
        title="Ode to Joy",
        composer="Beethoven",
        file_url="https://www.youtube.com/watch?v=dQw4w9WgXcQ", # Has YouTube URL, but BitMidi should win first
    )

    # Mock BitMidi provider
    mock_provider = AsyncMock()
    mock_provider.search.return_value = [
        DummySearchResult("bitmidi-999", "Ode to Joyful Noise"),  # different title: must be skipped
        DummySearchResult("bitmidi-123", "Ode to Joy"),
    ]
    mock_provider.get_raw_data.return_value = b"mock-midi-data-bytes"
    missions = [{"expectedNotes": ["E4", "E4", "F4"]}]

    with patch("app.services.orchestrator.source_discovery.search_engine.get_provider", return_value=mock_provider), \
         patch("app.api.import_song._run_pipeline", return_value=({"bpm": 90}, [], [], [], missions, 1)), \
         patch("asyncio.create_subprocess_exec") as mock_exec:

        job_id = await SourceDiscoveryService.discover_and_analyze(song, user_id, db_mock)

        assert job_id is None  # MIDI needs no job: notes live in song.missions
        assert song.missions == missions and song.bpm == 90
        mock_provider.get_raw_data.assert_called_once_with("bitmidi-123")
        assert not mock_exec.called
        db_mock.commit.assert_called_once()


@pytest.mark.anyio
async def test_discover_and_analyze_youtube_fallback_success():
    """Verify that if BitMidi returns nothing, we fall back to downloading YouTube audio via yt-dlp."""
    db_mock = MagicMock()
    db_mock.query.return_value.filter.return_value.first.return_value = None

    user_id = uuid.uuid4()
    song = Song(
        id=uuid.uuid4(),
        title="Perfect",
        composer="Ed Sheeran",
        file_url="https://www.youtube.com/watch?v=2Vv-BfVoq4g", # YouTube URL present
    )

    # BitMidi returns no results
    mock_provider = AsyncMock()
    mock_provider.search.return_value = [DummySearchResult("bitmidi-1", "Perfect Strangers")]

    # Mock subprocess call to simulate successful yt-dlp download
    mock_proc = AsyncMock()
    mock_proc.returncode = 0
    mock_proc.communicate.return_value = (b"ytdlp stdout", b"ytdlp stderr")

    # We also mock write_bytes / read_bytes on the downloaded file by patching tempfile.TemporaryDirectory
    # and writing a dummy wav file inside it.
    original_tempdir = tempfile.TemporaryDirectory

    class MockTemporaryDirectory:
        def __init__(self, *args, **kwargs):
            self.temp_dir = original_tempdir(*args, **kwargs)
            self.name = self.temp_dir.name
            # Create a dummy wav file so glob works
            dummy_file = Path(self.name) / "audio.wav"
            dummy_file.write_bytes(b"mock-downloaded-wav-data")

        def __enter__(self):
            return self.name

        def __exit__(self, exc_type, exc_val, exc_tb):
            self.temp_dir.__exit__(exc_type, exc_val, exc_tb)

    job = uuid.uuid4()
    melody = [(0.0, 0.5, 60, 80, 0.9)]
    with patch("app.services.orchestrator.source_discovery.search_engine.get_provider", return_value=mock_provider), \
         patch("asyncio.create_subprocess_exec", return_value=mock_proc) as mock_exec, \
         patch("tempfile.TemporaryDirectory", MockTemporaryDirectory), \
         patch("app.api.import_song._transcribe_melody", return_value=(melody, 100)) as mock_transcribe, \
         patch("app.api.import_song.save_transcribed_melody", return_value=job) as mock_save:

        job_id = await SourceDiscoveryService.discover_and_analyze(song, user_id, db_mock)

        assert job_id == job
        assert not mock_provider.get_raw_data.called  # "Perfect Strangers" is not "Perfect"
        assert mock_exec.called
        # Production installs yt-dlp as a console script (the same command used
        # by Docker and the local virtualenv), so invoke that supported entry
        # point instead of assuming a particular system Python executable.
        args, kwargs = mock_exec.call_args
        assert args[0] == "yt-dlp"
        assert "https://www.youtube.com/watch?v=2Vv-BfVoq4g" in args

        assert mock_transcribe.called
        assert mock_save.call_args.args[3] == melody
        assert mock_save.call_args.kwargs["audio_format"] == "wav"
        assert song.bpm == 100
