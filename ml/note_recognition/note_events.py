"""Common input and output for offline phrase transcription."""

from typing import NamedTuple, Protocol

import numpy as np
from numpy.typing import NDArray


class NoteEvent(NamedTuple):
    """Unquantized seconds from clip start, MIDI pitch (0–127), confidence (0–1)."""

    onset_time: float
    offset_time: float
    pitch: int
    confidence: float


class PhraseTranscriber(Protocol):
    """Analyze the complete mono float32 waveform at the given sample rate."""

    def __call__(self, audio: NDArray[np.float32], sample_rate: int, /) -> list[NoteEvent]: ...
