# Note recognition baseline

This project will benchmark non-ML note recognition on complete phrases. The learner records a phrase, then the recognizer analyzes the clip. This project has its own dependencies and environment. It is independent of the backend and the existing ML training stack.

## Setup

Use Python 3.12. Setup was verified with 3.12.10 on Apple Silicon. From the repository root, create the dedicated environment, install the pinned dependencies, and run the setup check in one command:

```sh
sh ml/note_recognition/scripts/setup.sh
```

The environment lives in `.venv/` inside this directory. The setup check imports the audio and evaluation libraries and verifies the planned API entry points. To rerun the check without installing anything, run `.venv/bin/python -m scripts.check_setup` from this directory. The standalone recorder and label tools are covered in the recording protocol below. The recognition implementation and evaluation runner are subsequent steps. Use seed 2026 for later seeded procedures and record it alongside the data split and evaluation configuration.

## Shared phrase interface

[PhraseTranscriber](note_events.py) is a callable that takes a complete mono float32 waveform and its sample rate in Hz. It returns a list of `NoteEvent(onset_time, offset_time, pitch, confidence)` tuples. A recognizer returns audio-derived onset and offset in seconds from the start of the clip, integer MIDI pitch, and confidence in `[0, 1]`. Overlapping notes are valid. An empty list means the recognizer detected no notes. Record confidence without assuming that two recognizers' scores are equally calibrated.

The baseline and a later CNN–BiLSTM adapter will receive the same decoded clips, without the reference notes. Both outputs will go through the same tolerance-aware scoring in `eval/`. Keep the recorded onset and offset values at full precision. Calibration aligns the reference timestamps with the audio timebase. It does not quantize or rewrite detections.

The existing stack is a CNN–BiLSTM transcription model. `best.pt` is a one-epoch smoke checkpoint trained on random tensors. Its 0.4715 onset F1 is not a real result and will not appear in results tables. Its BiLSTM uses future context. A live version would need bounded lookahead, which is future work. This phase does not load that checkpoint, download MAESTRO, or train a model.

## Planned baseline and scoring

The baseline will measure onsets and durations from the audio. Use the live detector's volume gate, clarity gate, and 60 ms stability check as references. An energy gate can suppress silence and a voiced-confidence gate can reject unclear pitches. pYIN confidence is distinct from Pitchy's clarity scale. Test whether a short stability check helps before keeping it, since a fixed minimum can drop genuine short notes. Stability can qualify a detection while leaving its onset at the original audio onset.

Use the lesson's 100 ms timing tolerance. The app's labels are `correct`, `wrong_pitch`, `early`, `late`, and `missed`. Keep `extra` in evaluation only. The app will not be connected during this phase.

## Record the datasets

Follow the [Step 3 recording protocol](RECORDING.md) and the [GarageBand phrase card](GARAGEBAND.md). The plan calls for 57 takes: 32 scored Melodix clips, 20 scored GarageBand clips, three pilots and two Melodix calibration clips. The annotation target for hand-marked attacks is about 25 ms. Evaluation uses the separate 100 ms scoring window. Candidate onsets are draft assistance only.

Reserve the preassigned held-out portion of each set before tuning. Report **on-screen piano (Melodix sound, automatic labels)**, **phone GarageBand (sampled piano, manual labels)**, and FluidSynth synthetic separately, with clip counts and total minutes beside each result.

**Limitation:** No real-instrument evaluation exists. The Melodix recordings measure the app's own sound through laptop speakers and mic. The phone recordings measure GarageBand samples through a different speaker. Claims about acoustic pianos require recordings of one.
