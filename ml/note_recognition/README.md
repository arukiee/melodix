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

## Step 3 benchmark data

Start with MIDI-labeled phrases. The generator renders **24 FluidSynth clips** from known MIDI: six isolated notes, six unmodified melodies, four chords, and eight altered melodies. Each of two melody families has one wrong-note, one early, one late, and one missed-note variant. The altered clips are rendered from performed MIDI. The original intended MIDI is also saved so mistake scoring can use the phrase the player was asked to perform.

This build has 12 tuning clips (1.32 minutes) and 12 held-out clips (1.40 minutes). Keep the variants with their original melody when selecting thresholds and leave held-out clips for the final run. These short, direct renders are a controlled benchmark. They do not measure laptop-mic or acoustic-piano performance.

From this directory, generate and validate the data:

```sh
.venv/bin/python -m scripts.render_synthetic --soundfont data/assets/TimGM6mb.sf2
.venv/bin/python -m scripts.labels --audit data/fluidsynth_benchmark
```

The [local recorder and calibration protocol](RECORDING.md) and [GarageBand phrase card](GARAGEBAND.md) remain available as optional follow-ups. The first benchmark requires no manual takes. Any future speaker-to-mic replay needs its own calibration and separate results. No public acoustic piano dataset has been downloaded or evaluated.
