# Optional mic and manual recording protocol

The first benchmark uses the MIDI-labeled dataset in the [project README](README.md). The manual recording plan below is retained for a separate capture experiment.

## How many clips

Record **57 takes**, totaling **14 min 25 sec of captured audio**. The pilot and calibration takes are outside scored results. Retakes replace a take with the same ID.

- **on-screen piano (Melodix sound, automatic labels)** has 32 scored clips at 15 seconds each (**8 min**). Record the 16 numbered phrases once with the app's sampled voice and once with its synthesized voice. Of the 32, the preassigned tune partition has 20 clips (5 min) and the held-out partition has 12 (3 min). Also record one 15-second pilot and one 20-second calibration per voice.
- **phone GarageBand (sampled piano, manual labels)** has 20 scored clips at 15 seconds each (**5 min**). The [phone recording card](GARAGEBAND.md) gives every phrase and planned mistake. The tune partition has 12 clips (3 min) and the held-out partition has 8 (2 min). Also record one 15-second pilot.
- **FluidSynth synthetic** is generated separately from MIDI. The verifier reports actual counts and duration for each partition.

This is a first comparative set for one laptop, one phone, and a limited number of playing conditions. No real-instrument evaluation exists. The held-out clips are reserved for final analysis after thresholds are frozen. Keep all versions of a numbered phrase in the preassigned partition. Setup clips are for checking the signal and measuring device latency.

## Capture both datasets

1. Run the [project setup](README.md), then start the standalone recorder from the repo root. This uses the frontend's existing Vite installation and imports its piano sounds.

   ```sh
   cd frontend
   npm run dev -- ../ml/note_recognition/recorder --config ../ml/note_recognition/recorder/vite.config.mjs
   ```

2. Open [the local recorder](http://127.0.0.1:5187/) in Chrome and allow the laptop mic. Select a clip. Keep one recorder tab active. Disconnect headphones and use the built-in speakers. The browser requests echo cancellation, noise suppression, and auto gain control **off**. All three actual values must show `false` before using the take. The raw JSON stores the request and the track's applied settings. It stays local. For phone placement, treat the distances on the recording card as targets and note the actual setup in your recording notes. Keep laptop speaker volume and mic selection fixed across Melodix takes.
3. Use the silent four-beat count-in and play on the visible beat cues. Leave space between notes, and for a chord press the notes together. The keyboard shows available laptop shortcuts. The automatic recording captures each Melodix press and release. The sampled voice uses the app's soundfont, which the app downloads on first use. The synth voice uses its oscillator sound and requires no soundfont download. Key release labels describe how long the input was held. The app voices use one-shot envelopes, so the acoustic tail may continue past that release.
4. At the end, download both files. Keep `<clip-id>.wav` and `<clip-id>.json` together with their original names in `data/melodix/{setup,tune,holdout}/` or `data/garageband/{setup,tune,holdout}/`. Save a retake as the intended clip only after listening to it. Chrome may suffix repeated downloads; remove the suffix when choosing the final pair. The recorder does not send the recording to a server.

## Pilot and calibration

Run the commands below from `ml/note_recognition/`. Repeat the two Melodix commands with `synthesized` in the filename for the other voice. For the GarageBand pilot, play C4, E4, G4, C4 on beats 1, 3, 5, 7 as displayed.

```sh
.venv/bin/python -m scripts.onset_tools pilot data/melodix/setup/m-pilot-sampled.json
.venv/bin/python -m scripts.onset_tools pilot data/garageband/setup/g-pilot.json
.venv/bin/python -m scripts.onset_tools calibrate data/melodix/setup/m-cal-sampled.json
```

Listen to the pilot WAV and verify all four attacks are clear. The pilot helper reports how many of the four expected windows contain an onset candidate and rejects an almost-silent or incomplete capture. For the Melodix calibration, follow the 12 displayed isolated notes at two-beat spacing. The calibration helper needs 12 detected attacks for 12 keys. It reports the signed mean (audio onset minus key event), sample standard deviation, and peak-to-peak spread. Above **50 ms peak-to-peak** it refuses calibration for timing labels. Repeat the take or change the recording setup before scoring. Use a fresh pilot and calibration if the mic, speaker route, volume, or processing settings change. GarageBand timing is annotated directly against the captured audio, so the laptop-key calibration applies only to Melodix.

## Ground truth and validation

The recorder saves expected events and actual events separately. Each event has MIDI `pitch`, `onset_time`, and `offset_time` in seconds. A planned mistake identifies its zero-based expected note index and its class. The validator derives each answer label from the event data and checks that the planted mistake actually happened. The `.verified.json` output is the input to later evaluation.

For Melodix, validate each numbered take with its matching calibration. The signed calibration mean is added to raw key-event references during validation. The raw JSON remains intact.

```sh
.venv/bin/python -m scripts.labels data/melodix/tune/m01-sampled.json \
  --calibration data/melodix/setup/m-cal-sampled.calibration.json
```

For GarageBand, make a draft plot and an Audacity label track template. From the waveform and spectrogram, hand-mark every actual note onset and end. Aim for about **25 ms** annotation accuracy where the attack is clear. In Audacity, import the WAV and the `.candidates.txt` label track. Correct the region bounds, add or remove regions, and replace every `DRAFT-N` with that note's MIDI pitch. For chords, create one region per pitch. Export the corrected labels as a three-column tab-separated file (start seconds, end seconds, MIDI pitch). Sonic Visualiser annotations can be converted to those same three columns. The label text must be an integer pitch. Do not use candidate times as truth until you have checked and corrected them.

```sh
.venv/bin/python -m scripts.onset_tools draft data/garageband/tune/g01.json
.venv/bin/python -m scripts.labels data/garageband/tune/g01.json \
  --reviewed data/garageband/tune/g01.reviewed.txt
.venv/bin/python -m scripts.labels --audit data
```

Repeat validation for every scored clip. The audit checks every finalized label it finds and prints per-set, per-split clip counts and minutes. Compare those counts with the plan to spot missing recordings. Validation rejects an unexpected note count or a planned timing/pitch mistake that did not occur. If it rejects a take, inspect the label or re-record the phrase. The draft helper cannot produce a verified label file.

## Regenerate the separate synthetic set

The render command requires [FluidSynth](https://www.fluidsynth.org/) and a piano SoundFont. The first run used FluidSynth 2.6.1 with [Debian's TimGM6mb SoundFont](https://packages.debian.org/bullseye/all/timgm6mb-soundfont/download). Use a new output directory when re-rendering. The tool keeps the MIDI files and records the SoundFont's SHA-256 and the renderer version in every reference file.

```sh
.venv/bin/python -m scripts.render_synthetic --soundfont data/assets/TimGM6mb.sf2
.venv/bin/python -m scripts.labels --audit data/fluidsynth_benchmark
```
