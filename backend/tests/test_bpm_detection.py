import numpy as np

from app.services.music_engine.bpm_detector import BPMDetector


def test_bpm_detector_confidence():
    result = BPMDetector().detect_bpm(np.array([]), 22050)
    assert result["tempo_bpm"] == 0.0
    assert result["confidence"] == 0.0


def test_bpm_detector_valid_audio():
    sr = 22050
    audio = np.zeros(sr * 5)
    for i in range(0, len(audio), sr // 2):
        audio[i:i+100] = 1.0
    result = BPMDetector().detect_bpm(audio, sr)
    # Beat tracker frames are spaced 512 samples apart.
    assert abs(result["tempo_bpm"] - 120) < 4
    assert 0 < result["confidence"] <= 1
    assert len(result["beat_times"]) >= 7
