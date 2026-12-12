# Note recognition baseline

This project will benchmark non-ML note recognition on complete phrases. The learner records a phrase, then the recognizer analyzes the clip. This project has its own dependencies and environment. It is independent of the backend and the existing ML training stack.

## Setup

Use Python 3.12. Setup was verified with 3.12.10 on Apple Silicon. From the repository root, create the dedicated environment, install the pinned dependencies, and run the setup check in one command:

```sh
sh ml/note_recognition/scripts/setup.sh
```

The environment lives in `.venv/` inside this directory. The setup check imports the audio and evaluation libraries and verifies the planned API entry points. To rerun the check without installing anything, run `.venv/bin/python -m scripts.check_setup` from this directory. The recording tools, recognition implementation, and evaluation runner are subsequent steps. Use seed 2026 for later seeded procedures and record it alongside the data split and evaluation configuration.

## Shared phrase interface

[PhraseTranscriber](note_events.py) is a callable that takes a complete mono float32 waveform and its sample rate in Hz. It returns a list of `NoteEvent(onset_time, offset_time, pitch, confidence)` tuples. A recognizer returns audio-derived onset and offset in seconds from the start of the clip, integer MIDI pitch, and confidence in `[0, 1]`. Overlapping notes are valid. An empty list means the recognizer detected no notes. Record confidence without assuming that two recognizers' scores are equally calibrated.

The baseline and a later CNN–BiLSTM adapter will receive the same decoded clips, without the reference notes. Both outputs will go through the same tolerance-aware scoring in `eval/`. Keep the recorded onset and offset values at full precision. Calibration aligns the reference timestamps with the audio timebase. It does not quantize or rewrite detections.

The existing stack is a CNN–BiLSTM transcription model. `best.pt` is a one-epoch smoke checkpoint trained on random tensors. Its 0.4715 onset F1 is not a real result and will not appear in results tables. Its BiLSTM uses future context. A live version would need bounded lookahead, which is future work. This phase does not load that checkpoint, download MAESTRO, or train a model.

## Planned baseline and scoring

The baseline will measure onsets and durations from the audio. Use the live detector's volume gate, clarity gate, and 60 ms stability check as references. An energy gate can suppress silence and a voiced-confidence gate can reject unclear pitches. pYIN confidence is distinct from Pitchy's clarity scale. Test whether a short stability check helps before keeping it, since a fixed minimum can drop genuine short notes. Stability can qualify a detection while leaving its onset at the original audio onset.

Use the lesson's 100 ms timing tolerance. The app's labels are `correct`, `wrong_pitch`, `early`, `late`, and `missed`. Keep `extra` in evaluation only. The app will not be connected during this phase.

## Recording requirements for Step 3

- **Capture settings.** For both sets, request `echoCancellation: false`, `noiseSuppression: false`, and `autoGainControl: false` on the laptop mic. Log the settings actually applied by the browser. Check a pilot recording for audible, detectable notes before recording either set.
- **on-screen piano (Melodix sound, automatic labels).** Play through the laptop speakers into the laptop mic. Save the played note, key press time, and key release time with each clip. For planted mistakes, keep the expected phrase separately and derive the mistake labels from what was played. Record whether the app voice was sampled piano or synthesized.
- **Calibration.** For Melodix, record evenly spaced isolated key presses. Compare key-event times with detected audio onsets, report the mean offset and spread, and apply the mean correction to the key-event reference times when scoring. Flag spread above 50 ms because it makes early and late labels unreliable at the 100 ms tolerance. The phone set uses onset times hand-marked directly in the captured audio.
- **phone GarageBand (sampled piano, manual labels).** Play through the phone speaker into the laptop mic. Step 3 will supply about 20 written phrases, a count-in, near/far and noisy-room variations, and a filename and label convention for expected notes, actual notes, planted mistakes, and hand-marked onsets.
- **Annotation.** A Step 3 tool will plot candidate onsets on a waveform and spectrogram and export a draft template for correction in Audacity or Sonic Visualiser. Candidate times remain drafts until hand-corrected and validated. Aim to mark onsets within about 25 ms. This is an annotation target. Scoring uses the 100 ms timing tolerance.
- **Dataset separation.** Reserve a held-out portion of each set before tuning. Keep related takes or variants of the same phrase on the same side of the split. Report Melodix, phone GarageBand, and exact-reference FluidSynth data separately, with clip counts and total minutes beside each result. Choose the clip counts, durations, and detailed protocol in Step 3.

**Limitation:** No real-instrument evaluation exists. The Melodix set measures the app's own sound through laptop speakers and mic. The phone set measures GarageBand samples through a different speaker. Claims about acoustic pianos require recordings of one.
