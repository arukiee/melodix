"""Check the audio and evaluation imports without running recognition."""

import sys

import librosa
import mir_eval.transcription
import numpy
import scipy
import soundfile

from note_events import NoteEvent


def main() -> None:
    if sys.version_info[:2] != (3, 12):
        raise SystemExit("Use the project Python 3.12 environment.")
    assert callable(librosa.onset.onset_detect)
    assert callable(librosa.pyin)
    assert callable(librosa.cqt)
    assert callable(mir_eval.transcription.precision_recall_f1_overlap)
    assert NoteEvent._fields == ("onset_time", "offset_time", "pitch", "confidence")
    print(f"Python {sys.version.split()[0]}")
    for module in (librosa, mir_eval, numpy, scipy, soundfile):
        print(f"{module.__name__} {module.__version__}")
    print("Audio and scoring dependencies imported successfully.")


if __name__ == "__main__":
    main()
