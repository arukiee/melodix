# Melodix local release checks · 18 December 2026

**Release held.** Tested with disposable email accounts through the existing signed-in app, Vite on 5185 and FastAPI on 8184. Browser checks below are observations from local Chromium automation. The browser driver was temporary. The commands below run the repository tests, followed by manual steps to repeat the browser checks. No shared database upgrade, push or deployment.

## Signed-in acceptance

See the [25-unit Course verification](docs/course-verification/README.md) for the current Section 1 checks. [Standard song scoring](docs/course-verification/README.md#standard-song-scoring) passed on disposable SQLite, including rejected totals and a recovered save. [PostgreSQL and legacy regression checks](docs/course-verification/README.md#postgresql-and-legacy-regression-checks) passed, including the populated upgrade, database restore, concurrent saves, rollback, signed-in Unit 1, 372 app tests and all 92 legacy tests. Combined database and private recording restore remains open.

- [x] Register, then use /login → /onboarding → /dashboard. Beginner, no piano, 10 minutes showed the built-in keyboard path, Unit 1 and 0/10 after reload. Experienced placement passed C and missed D, placing at Unit 2. Teacher opened /teacher. Both could switch to teacher. No universal test password.
- [x] /course → /course/lessons/s1-u1-drills → s1-u1-song → s1-u2-drills → s1-u2-song. Replay, miss D, check the cue about the two black keys, answer another question, retry D. Drills retained the independent miss (667). Play CCCC then CDCD in wait and timed runs. Both songs scored 1000. Reload resumed Unit 3. At 80 BPM, holding C for 100, 760 and 1350 ms gave short, correct and long respectively.
- [x] /course/lessons/s1-u7-drills after placement setup via API. Select C4 and G4, check for missing E4, add E4 with laptop D and check again. This verifies chord selection, not acoustic chord detection.
- [x] Jingle Bells via Library, then /course Continue → /studio/0145e53f-46ed-418f-93cc-db9faa5a0c5c?phase=1 on this test database. Old uniform 500 ms spacing squeezed nine attacks into eight beats. Corrected the 110 BPM phrase to E4 seven times then G4 C4 D4 E4 at beats 0,1,2,4,5,6,8,9,10,11,12. First eight beats contain six attacks. Compare Listen first with Play now, clicks and laptop D×7 G A S D. All 11 Web Audio sample fingerprints agreed. No relative octave mismatch found. The strongest short-window C4 harmonic read as MIDI 79 on all three paths, so this is not independent tuning certification. Wrong C4 and 2.25 s pause left Learn at 0/11. Four-count timed hook at 49.5 BPM scored 100%. Saved BPM rounds to 50.
- [x] /library → /song/79dfa6cd-c68e-41b1-b3d6-63588a4a5fd5 → /studio/:id for seeded Ode to Joy, no processing job. Reference MIDI 64 64 65 67 67 65 64 62 on beats 0–7 at 120 BPM. Play C4 for F4 twice at the 72 BPM hook. Both attempts scored 87.5%. E4 F4 G4 drill at 54 BPM and original retry each scored 100%. Session and note rows persisted. Tested laptop and virtual keys. Separate laptop runs missed repeated note 2 (87.5%) and reported extra C4 (96.9%) without shifting suffix matches. Check exact, substituted, inserted, deleted, repeated and tempo-scaled cases in the alignment tests. Live timing feedback needs multiple deviations.
- [x] /upload → /api/v1/import/commit → /library → /song/:id → /studio/:id. Use backend/app/tests/fixtures/Two Lanterns.mid, an original 100 BPM, 4/4 fixture. Check E4 G4 A4 F4 on beats 0–3 and held C3 E3 G3 then F3 A3 C4 on beats 0 and 2. C4 belongs to the left track. Review each mission before practice. Five right-hand stages, left roots and chords at 60, both at 80, full arrangement at 100. The five scored sessions saved 2, 6, 6, 10 and 10 correct notes respectively. Final session 99ac0d6d-2d44-4315-aff2-b1f9ecceb8f6. Scheduled simultaneous virtual-key events were used for chords. Duplicate dialog handling interrupted the test after the last save. A separate login and reload confirmed 100% and 10/10 missions. API tests reject missing review confirmation with 409 and score imported missions from stored notes. Confirmation is a learner acknowledgement, not proof of musical correctness.
- [x] /friends request and acceptance in two accounts survived reload. /teacher/classes created a second class and reopened the first with two API-enrolled students. /teacher/assignments/create sent classwide and individual tasks. /classes/:id question and teacher reply persisted. /dashboard showed assigned work and 3/30 min from 187 seconds. /progress opened.
- [x] Recorded test audio through the app and submitted to /students/me/assignments/:id/submit-audio. Teacher playback from /teacher/submissions/:id/audio advanced 0.79 s. Performance showed 88, teacher marked 94, recipient saw feedback after reload. Storage used the MinIO client against Moto S3. Tests covered another teacher's list, audio and grade access, private cache headers, peer isolation and blocked self-promotion to ADMIN.
- [x] Invalid WAV returned 415, then MIDI upload succeeded. Simulated MIDI held two keys independently, including duplicate input and releases. Simulated microphone played a melody. Deny either device and recover with laptop input. Mic is melody-only.

## Upload comparison

Run the trusted Ode phrase first. Synthetic mono WAV, 44.1 kHz, five seconds, 500 ms lead-in and spacing, 420 ms per note. Four sine partials at amplitudes 0.68, 0.22, 0.08, 0.03 with 8 ms attack, exponential decay exp(-5t) and 20 ms release. Onset errors below are measured against the MIDI grid in milliseconds. Negative means early.

| Stage | Missed / extra / substituted | Matched onset errors |
|---|---|---|
| /api/v1/import/audio, raw Demucs + torchcrepe route | 0 / 0 / 0 | 0, 0, −50, 0, 0, −50, 0, −10 (mean absolute 13.75) |
| Basic Pitch direct on same WAV | 0 / 2 / 0 | −12.4, −1.5, −2.3, −1.8, −2.6, −15, +7.5, −3.6 (mean absolute 5.84). Extra G5 twice |
| Generated full melody after fix, normalized to 120 BPM and first attack | 0 / 0 / 0 | 0, −1.9, −128.4, −5.8, −7.7, −134.2, −136.1, −138.0 |

The first raw discrepancy was onset timing. The first extra pitches on the active route appeared in arrangement. It previously added C3 E3 G3, stored 11 notes, and the generated melody scored 50% against the grid. Removed invented accompaniment. Fresh import stored eight right-hand notes. The generated beats compared with ideal playing at 120 BPM now score 1.0 in score_segment at 150 ms tolerance. The estimate is still 117 BPM and quantization still moves notes. A passing match hides that drift. No model replacement or rewrite of cached conversions. Use reviewed MIDI for grading.

## Repeatable checks

Run from the project root with local development environment settings. Keep the database export in the same shell. Use a separate local test bucket for recording checks.

```sh
set -e
work=$(mktemp -d)
export DATABASE_URL="sqlite:///$work/check.db"
python3.11 -m venv "$work/env"
. "$work/env/bin/activate"
cd backend
python -m pip install -r requirements.txt basic-pitch==0.4.0 torchcrepe==0.0.24
python -m pip check
python -m alembic upgrade head
python -m app.db.seed_section_one
python -c 'import main; print(main.app.title)'
python -m pytest -q tests/test_classroom_permissions.py tests/test_teacher_views.py tests/test_teacher_api.py tests/test_audio_import.py app/tests/unit/test_assignment_audio.py
python -m pytest -q app/tests/unit/{test_importers,test_validation_chords,test_learnable,test_placement,test_practice_session_persistence,test_practice_alignment,test_assignment_audio,test_section_one_seed,test_seeded_song_library,test_curriculum_5_steps,test_song_learning_stages,test_practice_session_service,test_student_summary,test_skill_mastery,test_course_coach}.py
cd ../frontend
npm ci --no-audit --no-fund
node_modules/.bin/tsc -b --pretty false
for t in scoring learning songrun notes activity result time; do npm run test:$t; done
npm run build
```

Use Bash or zsh for brace expansion. Fresh Python 3.11 install, pip check, migration, import and 24 focused tests passed. The 106 unit tests ran in the existing environment. All seven frontend scripts, typecheck and build passed. Clean offline npm install, build and scoring also passed on the current frontend copy. Build warnings include chunk size and mixed dynamic/static imports. A clean Python 3.12 resolution selected an old resampy using removed imp. Use 3.11 for this check.

## Remaining gates

- [ ] Record a licensed or original real piano take with human-checked MIDI. Compare raw, arranged and taught notes per hand, tempo, missed/extra pitches and onset errors. Repeat with Kong once a local checkpoint is available. The independent benchmarks below use synchronized performance MIDI without hand labels. Kong remains untested. Verify editing and reimport after correction, variable tempo and unlabeled hands. Current fixture has explicit hand tracks and one tempo.
- [ ] Connect a physical MIDI keyboard, hold C E G, release in reverse, disconnect and reconnect. On an acoustic piano check C4 D4 with room noise, permission denial and melody-only messaging. Check timing latency under load. No physical input verified.
- [x] Local MinIO submission, playback and unauthorized reads passed. See the recording storage check below.
- [x] Rehearse populated synthetic upgrades and backup recovery on both databases. See the recovery check below.
- [ ] Google sign-in was not verified (button request returned 403).
- [ ] Verify direct Jingle suggestion after Unit 7, broader course progression, all search providers and independent audio tuning. Verify authenticity requirements for consequential grading. The server scores reported presses but cannot prove who played.

## Working-tree file inventory

Relevant changes at verification, including files with pre-existing edits. Excludes the unrelated staged melody_extractor.py and preserved guest-only PhraseLesson.tsx and ode.ts.

- `backend/app/api/course.py`
- `backend/app/api/import_song.py`
- `backend/app/api/practice.py`
- `backend/app/api/songs.py`
- `backend/app/api/student_classroom.py`
- `backend/app/api/teacher.py`
- `backend/app/api/users.py`
- `backend/app/db/seed_notes.py`
- `backend/app/models/discovery.py`
- `backend/app/schemas/progress.py`
- `backend/app/schemas/teacher.py`
- `backend/app/services/music_engine/converters/mission_builder.py`
- `backend/app/services/music_engine/converters/timeline_builder.py`
- `backend/app/services/music_engine/curriculum.py`
- `backend/app/services/music_engine/importers/chord_extractor.py`
- `backend/app/services/music_engine/importers/midi_importer.py`
- `backend/app/services/music_engine/note_alignment.py`
- `backend/app/services/music_engine/practice_session_service.py`
- `backend/app/services/music_engine/score_constants.py`
- `backend/app/services/search/providers/local_db.py`
- `backend/app/services/student_summary.py`
- `backend/app/tests/unit/test_assignment_audio.py`
- `backend/app/tests/unit/test_importers.py`
- `backend/app/tests/unit/test_placement.py`
- `backend/app/tests/unit/test_practice_alignment.py`
- `backend/app/tests/unit/test_seeded_song_library.py`
- `backend/app/tests/unit/test_song_learning_stages.py`
- `backend/tests/test_audio_import.py`
- `backend/tests/test_classroom_permissions.py`
- `frontend/src/api/classroom.ts`
- `frontend/src/api/practice.ts`
- `frontend/src/components/Library/SongDetailModal.tsx`
- `frontend/src/components/SongPlayer.tsx`
- `frontend/src/components/Studio/FocusKeyboard.tsx`
- `frontend/src/components/Studio/LearnModeWorkspace.tsx`
- `frontend/src/components/Studio/NoteRunway.module.css`
- `frontend/src/components/Studio/NoteRunway.tsx`
- `frontend/src/components/Studio/PerformModeWorkspace.tsx`
- `frontend/src/components/Studio/PracticeModeWorkspace.tsx`
- `frontend/src/components/UnitIntro.tsx`
- `frontend/src/context/UserContext.tsx`
- `frontend/src/services/audioEngine.ts`
- `frontend/src/services/inputSource.ts`
- `frontend/src/services/liveNoteDetector.ts`
- `frontend/src/services/noteScoring.test.ts`
- `frontend/src/services/noteScoring.ts`
- `frontend/src/services/songRun.ts`
- `frontend/src/services/usePlaybackController.ts`
- `frontend/src/types/soundfont-player.d.ts`
- `frontend/src/views/Assignments.tsx`
- `frontend/src/views/CreateAssignment.tsx`
- `frontend/src/views/Dashboard.tsx`
- `frontend/src/views/Onboarding.tsx`
- `frontend/src/views/SectionOneLesson.tsx`
- `frontend/src/views/StudentClassDetail.tsx`
- `frontend/src/views/Studio.tsx`
- `frontend/tests/learning.test.ts`
- `frontend/tests/pianoNotes.test.ts`
- `frontend/tests/songRun.test.ts`
- `RELEASE_CHECKLIST.md`
- `backend/alembic/versions/p7c8d9e0f1a2_assignment_recipient_and_question.py`
- `backend/app/tests/fixtures/Two Lanterns.mid`
- `frontend/src/components/Studio/InstrumentInput.tsx`
- `frontend/src/services/mistakeDrill.ts`

## Library → Studio checkpoint · 18 December 2026

Signed-in Chromium, frontend 5185 and API 8187, disposable copy of the local Library database. The two MIDI files in backend/app/tests/fixtures are original test arrangements. Upload each on /upload under your own test account, reopen it in /library → Review notes → Whole Melody — full speed → Notes sound right → Practice. Select Practice one phrase to step through the arrangement. These are private uploads.

- [x] Lantern Road.mid, 96 BPM. 192 notes in 24 groups of eight attacks. [Before](docs/library-verification/before.png) reproduces the pre-window NoteRunway component and styles only in an isolated browser. [After](docs/library-verification/practice.png) is a fresh sign-in to the same Studio route at 1280 × 800. [Phone](docs/library-verification/practicemobile.png) shows phrase 2 at 390 × 844. Next, Previous and Loop checked in Learn. At 72 BPM in Practice the eight keyboard attacks scored 100% in a phrase drill. The one-beat and half-beat highlights measured 829 and 419 ms.
- [x] Range Steps.mid at 120 BPM. The first C4, D4 and repeated C4 Web Audio starts were 5878, 6385 and 6885 ms on the browser clock. The D4 highlight ran from 6391 to 6640 ms, followed by a 251 ms rest before C4. Bars measured 24 and 12 pixels. These are browser event measurements, not acoustic output latency.
- [x] [First range](docs/library-verification/low.png) A S A W E T Y U with repeated keydown, then [higher range](docs/library-verification/high.png) A W S E D F T G. Both phrases advanced correctly. Practice showed the new binding before the count-in. [C2 and C7](docs/library-verification/blocked.png) disabled timed start pending explicit alternative input. Both on-screen pitches were clickable. Physical rollover and MIDI remain unverified.
- [x] Search Baby Justin Bieber → [Baby (feat. Ludacris)](docs/library-verification/baby.png) by Justin Bieber, Apple Music → No verified arrangement → Upload MIDI. The original problematic import was absent. No pitch or timing claim for this recording.
- [x] 31 focused backend tests across test_seeded_song_library, test_practice_alignment, test_song_learning_stages, test_importers and test_practice_session_service. Frontend test:notes (3), test:learning (10), npm run build including tsc passed. Existing bundle size and mixed import warnings remain.
- [ ] Keep commercial recordings out of the graded catalog without checked scores. See the recorded piano checkpoint below for separate pitch, onset and release measurements.

## Shared piano and Course follow-up

On a fresh disposable student, choose beginner, no piano and ten minutes. Open [Course](http://127.0.0.1:5185/course) → Start Unit 1 → Hear C4 → tap C → Start the drills. Name and place C, reload Course and follow Continue. Try E and pause in Wait for me, then play C four times. Select Standard, wait four beats, play A A A A on laptop at 100 BPM. Repeat in Unit 2 with A S A S. Intentionally miss D in the drills, complete the intervening question and retry D. The independent score stayed 667/1000.

[Previous C introduction](docs/course-verification/beforecwide.png) · [Unit path](docs/course-verification/freshpath.png) · [Desktop](docs/course-verification/freshc.png) · [390 px](docs/course-verification/freshphone.png) · [D comparison](docs/course-verification/freshd.png) · [Unit 5 tune](docs/course-verification/mary.png)

A separate test student used placement API setup through Unit 4, then Course → Continue → Hear E4 → tap E4 → D S A S D D D. The guided tune advanced into the staff drills. This does not cover uninterrupted progression through all five units.

Measured Web Audio output before the destination, without recording other apps. Used 320 ms of the attack at 48 kHz, a Hann spectrum with harmonic summation and an autocorrelation check. The fundamental was the strongest partial in all nine captures. C4 and D4 used Hear in Units 1 and 2. Jingle Bells used Course → Assignments and songs in progress → Continue → Whole Melody → Listen first, after opening the song from Library.

| Note | Preview / laptop / on-screen fundamental, Hz | RMS range | Minimum normalized attack correlation to preview |
|---|---|---|---|
| C4 | 262 / 262 / 262 | 0.01685–0.01686 | 0.998 |
| D4 | 294 / 294 / 294 | 0.01648–0.01658 | 0.935 |
| Jingle opening E4 | 330 / 330 / 330 | 0.00850–0.00866 | 0.981 |

The sampled path uses the same FluidR3 grand piano and unity gain for previews and virtual keys. The sound stops on release for played keys. These checks cover the local sample path, not speaker calibration or forced sample failure. Hold cues are separate from the existing Course pitch and timing grade. Tests include npm run test:songrun, test:notes, test:learning and test:scoring.

## Recorded piano checkpoint — preview only

- [x] Local noncommercial evaluation using Google LLC [MAESTRO v3.0.0](https://magenta.tensorflow.org/datasets/maestro) under [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/). Bach BWV 885, Yamaha Disklavier, paired performance MIDI. Use the original WAV and MIDI for `2011/MIDI-Unprocessed_22_R1_2011_MID--AUDIO_R1-D8_12_Track12_wav`. The benchmark checks both hashes, crops temporary clips and clips reference releases at each boundary. Keep files outside the repo. No commercial redistribution clearance assumed.
- [x] From backend with the local Demucs, torchcrepe, Basic Pitch 0.4 ONNX, mir_eval and weights installed, run `PYTHONPATH=. OMP_NUM_THREADS=1 venv/bin/python app/tests/benchmarks/recorded_piano.py /path/to/take.wav /path/to/take.midi`. Uses an in-memory database and actual import endpoint. The two passages have overlapping voices. Neither is strictly monophonic.
- [x] Match pitches one-to-one in the same octave within 50 ms of the MIDI onset. Release also requires offset error within max(50 ms, 20% of the reference duration). Counts are matched / missed / extra. Errors are mean absolute milliseconds for onset-matched pairs. BPM is inferred from the audio, without a verified metrical tempo. MIDI key release may precede acoustic decay.

| Excerpt (s) | Route and stage | Attack counts · F1 | Including release · F1 | Onset / offset ms | BPM |
| --- | --- | --- | --- | --- | --- |
| 0–5.50 | Vocal raw, stored and lesson | 0/9/1 · 0 | 0/9/1 · 0 | No pairs | 65 |
| 0–5.50 | Piano raw, stored and lesson | 8/1/9 · .615 | 3/6/14 · .231 | 3.5 / 627.6 | 65 |
| 8.69–13 | Vocal raw, no lesson (422) | 0/12/0 · 0 | 0/12/0 · 0 | No pairs | — |
| 8.69–13 | Piano raw, stored and lesson | 12/0/11 · .686 | 4/8/19 · .229 | 10.1 / 645.7 | 66 |

The vocal tracker found only F♯3 in the opening, about 193 ms late, then cleanup raised it an octave. Piano-only skips vocal separation and melody cleanup. Raw, stored and full lesson events agree in pitch and time within 2 µs on both clips. Extra notes and inaccurate releases already exist at transcription. Hands are estimated by pitch. No Kong run without a local model and confirmed usage terms.

- [x] Signed-in Chrome on 5185 with only the test browser redirected to an isolated API on 8191 and a new SQLite database. Library → search Baby Justin Bieber → Baby (feat. Ludacris) by Justin Bieber → No verified arrangement → Upload MIDI → /upload. Select Piano-only recording. Invalid WAV returned 415, then the opening WAV opened /studio/:songId. Verified 17 detected notes across two phrases, Listen first/Stop, Next phrase, Restart preview, reload, disabled Practice/Perform, no MIDI approval, corrected MIDI link. The UI checks used a fresh import followed by cached reloads. API rejects scoring even with a claimed review ID. TypeScript/Vite build and 18 backend tests passed across test_audio_import, test_song_note_link and test_learnable.
- [ ] Release gate stays open. Check corrected attacks and releases on more independent performances before allowing grading. Keep trusted, reviewed MIDI as the fallback.
- [ ] Physical MIDI smoke test — connect a keyboard, open a reviewed C4–E4–G4 chord in Studio, grant MIDI access and select the device. Press all three, release E4 first, then the others. Verify MIDI 60/64/67, individual holds and releases, one onset per key and no stuck notes on disconnect. Deny access and recover with on-screen input.
- [ ] Acoustic smoke test — on a reviewed single-line C4 D4 E4 E4 exercise select microphone input, grant permission and play separated notes at 60 BPM with a pause. Check octave, two distinct E attacks, silence and no self-trigger from Listen. Try a chord and verify no chord grade. Deny permission, then switch to on-screen input and retry.

### Solo piano release experiment — keep offline

Append `--splits` to the recorded piano command above to compare the same Basic Pitch inference with and without joining quieter, exactly touching same-pitch fragments. No changes to grading, import defaults or preview eligibility. The script prints extra MIDI pitches with clip-relative seconds, signed release errors, pedal values, repeat matches and process CPU time. A preliminary check for an onset peak below 0.5 within two frames of a touching boundary joined nothing. No threshold sweep.

The opening G2 was one held key with four extra detections at 2.079, 3.124, 3.600 and 4.577 s. G3 at 1.033 s and F♯4 at 4.925 s were possible octave partials above real bass attacks. Do not suppress octaves indiscriminately. A3 at 4.507 s was 524 ms late and counted as both missed and extra. In the second excerpt G3 split again at 0.824 and 1.474 s. Neither excerpt has a real immediate same-pitch repeat.

| Seconds | Extra attacks before → after | Attack F1 | Attack + release F1 | Offset MAE ms |
| --- | --- | --- | --- | --- |
| 0–5.50 | 9 → 7 | .615 → .667 | .231 → .167 | 627.6 → 584.1 |
| 8.69–13 | 11 → 7 | .686 → .774 | .229 → .387 | 645.7 → 585.1 |
| 16.09–26.22 | 27 → 15 | .710 → .815 | .151 → .222 | 606.2 → 541.1 |
| 26.22–34.65 | 22 → 16 | .686 → .750 | .314 → .312 | 497.6 → 519.8 |
| 34.65–end | 21 → 16 | .675 → .720 | .250 → .240 | 514.0 → 509.4 |

Last three excerpts are non-overlapping temporal holdouts from the same take, not independent performances. Count only MIDI onsets inside each clip. Previously sounding notes at the last two cuts can create edge detections. Both runs matched 84/89 attacks, including 5/5 repeated pitches with a 0–200 ms gap. No guarantee for a softer restrike without a detectable gap.

| Pooled holdouts | Precision | Recall | F1 | Matched / missed / extra |
| --- | --- | --- | --- | --- |
| Attack baseline | .545 | .944 | .691 | 84 / 5 / 70 |
| Attack joined | .641 | .944 | .764 | 84 / 5 / 47 |
| Including release baseline | .182 | .315 | .230 | 28 / 61 / 126 |
| Including release joined | .214 | .315 | .255 | 28 / 61 / 103 |

Held-out process CPU in one run totaled 2.234 s for inference and event conversion plus 0.113 ms for joining, excluding imports, fixture preparation and evaluation. Offset MAE fell from 545.5 to 524.8 ms. Median signed error shifted from −79 to −42.5 ms and the middle 50% from [−890, +72] to [−676, +147] ms. Among baseline matches, 15/24 releases were early with sustain down (CC64 ≥64), 39/55 early with sustain up and 5/5 early at clipped ends. MIDI key-up is the reference regardless of pedal. Acoustic decay can explain late tails but cannot explain all the early cuts.

**Decision** — leave disabled. Release matches changed by +2, −1 and −1 across the holdouts. Fewer predictions raised precision without recovering more correct releases overall. In the opening, joining B♭3 changed a +9 ms release error to +520 ms. Next gate is an independent recording with soft repeats and pedal changes. Kong remains unavailable locally. Rechecked the original import/lesson benchmark, 18 backend tests and `npm run test:scoring`.

### Independent performances — reject the join

Two previously unused recordings from the [MAESTRO v3 test split](https://magenta.tensorflow.org/datasets/maestro), same noncommercial evaluation terms as above. Different years and source performances, no claim about performer identities. We retrieved only archive ranges for metadata, MIDI and opening audio. No audio or MIDI is bundled. Both clips use [0, 20) seconds, all note onsets, clipped key releases and no time alignment. No tuning or changes to the previous join or matching tolerances.

- Schubert, Wanderer Fantasy, `2006/MIDI-Unprocessed_10_R1_2006_01-04_ORIG_MID--AUDIO_10_R1_2006_03_Track03_wav`. 259 attacks, lowest MIDI 31, seven notes in the opening chord. CC64 ≥64 for 12.48 s.
- Debussy, Des pas sur la neige, `2018/MIDI-Unprocessed_Recital16_MID--AUDIO_16_R1_2018_wav--3`. 22 attacks, CC64 ≥64 for 15.44 s.

Run from backend with the two stems above as paths without extensions. The benchmark checks the first 20 seconds of decoded stereo PCM and the full MIDI hashes. Use the existing Basic Pitch 0.4 ONNX environment.

```sh
OMP_NUM_THREADS=1 PYTHONPATH=. python app/tests/benchmarks/recorded_piano.py --independent "$schubert.wav" "$schubert.midi" "$debussy.wav" "$debussy.midi"
```

Each metric cell shows precision / recall / F1. Pooling uses match counts, so Schubert accounts for 259 of the 281 reference attacks. Offset MAE uses only onset matches and that set changes between variants.

| Performance | Decoder | Pitch + onset | Pitch + onset + offset | Extra / missed attacks | Offset MAE ms |
| --- | --- | --- | --- | --- | --- |
| Schubert | Basic Pitch | .726 / .726 / .726 | .127 / .127 / .127 | 71 / 71 | 209.3 |
| Schubert | Joined | .806 / .625 / .704 | .134 / .104 / .117 | 39 / 97 | 287.7 |
| Debussy | Basic Pitch | .500 / .955 / .656 | .071 / .136 / .094 | 21 / 1 | 834.0 |
| Debussy | Joined | .568 / .955 / .712 | .108 / .182 / .136 | 16 / 1 | 757.8 |
| Pooled | Basic Pitch | .694 / .744 / .718 | .120 / .128 / .124 | 92 / 72 | 272.1 |
| Pooled | Joined | .769 / .651 / .705 | .130 / .110 / .119 | 55 / 98 | 341.6 |

Baseline matched 209 attacks and 36 with releases. Joining matched 183 and 31. Schubert rapid same-pitch matches fell from 59/80 to 44/80. Debussy had no repeats with gaps ≤200 ms. Process CPU for inference and conversion was 2.800 s and 2.248 s respectively, plus 0.198 and 0.036 ms for the join. Recording imports stay preview-only with corrected MIDI fallback.

For diagnosis only, extend a key released under sustain until CC64 falls below 64, same-pitch reattack or clip end, whichever occurs first. On the 133 affected Schubert baseline matches, MAE changed from 222.7 to 146.7 ms. On 13 Debussy matches it rose from 913.6 to 1168.2 ms. Pedal extension is an approximation of decay and does not consistently explain the errors. All reported grades above use key-up.

Kong was skipped. Neither the inference package nor its default checkpoint was installed. The [upstream loader](https://github.com/qiuqiangkong/piano_transcription_inference/blob/master/piano_transcription_inference/inference.py) would retrieve about 165 MB of weights. No additional model download or change to the project environment.

### Authorization and clean install follow-up

- [x] Added an HTTP regression in `backend/tests/test_teacher_views.py` with two teachers who both teach the same student. The second teacher, submitting student and classmate could neither list the first class’s submissions nor fetch audio nor grade by ID. Denials made zero calls to the mock recording store and left the grade unchanged. The owner could read the private, no-store response and grade.
- [x] Above clean install smoke passed in a temporary 3.11 environment with an empty SQLite database. The 24 tests include classroom permissions, teacher views/API, audio import and assignment audio. Clean npm ci using the offline cache, TypeScript/Vite build and scoring passed in a separate copy.
- [ ] Resolve inference reproducibility before publishing numeric guarantees. The fresh macOS 3.11 environment selected coremltools 9.0 without ONNX Runtime. The actual piano-only importer on the Debussy 20 s clip aborted under sandbox restrictions with Xbyak ARM64 error 11, then finished outside the sandbox with 42 notes at an estimated 117 BPM. The established Python 3.12 ONNX benchmark returned 42 notes too. Equal counts do not prove matching events. The API smoke fell back to local storage, so live MinIO still needs a test.

### Adaptive Studio checkpoint — Two Lanterns

Signed-in Chrome at 1440 × 1000 using the existing frontend on 5185. Only the disposable browser pointed to the isolated API on 8193. The test DB was a copy of an empty test schema. No ordinary account or application process was changed.

1. Upload [Two Lanterns.mid](backend/app/tests/fixtures/Two%20Lanterns.mid) at /upload. Open Library → Two Lanterns → Review notes → Meet the Song — the Hook → Notes sound right → Practice. The original MIDI has labeled left and right tracks at 100 BPM. This checkpoint used its right-hand hook E4 G4 A4 F4, MIDI 64 67 69 65 on beats 0–3. Each lasts a beat at the hook's 60 BPM. Confirmation only applies to this private MIDI mission.
2. [Clean](docs/library-verification/adaptive/adapt-clean.png) — passed. After four count-in beats, use on-screen keys. 100% pitch and timing with no correction or drill. One E4 release was unobserved and remained null. Previously a key moving during count-in caused a false 38 ms release. The keyboard now waits for mouse-up and the count-in reserves space.
3. [Deliberate errors](docs/library-verification/adaptive/adapt-mistakes.png) — passed. Try again, skip G4, play A4 for 140 ms and finish F4 on time. The coach identified phrase 1, right hand, missed G4 and short A4. A4 had the correct onset (+21 ms) and the release warning stayed separate from the 75% pitch and timing grade. No global tempo diagnosis.
4. [Practise this mistake](docs/library-verification/adaptive/adapt-drill.png) → [drill result](docs/library-verification/adaptive/adapt-drilled.png) → [Retry full phrase](docs/library-verification/adaptive/adapt-rerun.png) — passed. The E4 G4 A4 drill at 45 BPM scored 100% locally. The original four notes at 60 BPM scored 100% with observed holds of 837, 849, 841 and 835 ms. Continue advanced one mission.
5. Profile → Sign Out → /login → reopen /studio/:songId → reload. [Studio](docs/library-verification/adaptive/adapt-resumed.png) resumed Melody: One Note at a Time — Intro. [Progress](docs/library-verification/adaptive/adapt-sessions.png) showed three official sessions at 100%, 75%, 100%, a 92% rounded average and no mastery. GET /api/v1/practice/songs/:songId confirmed one of ten missions complete, 10% progress and three attempts. GET /students/me/sessions and /students/me/progress agreed. GET /api/v1/curriculum/student/state returned [identical note history](docs/library-verification/adaptive/adaptive-history.json) before and after a second sign-out, login and reload. Event UUIDs, hands, pitches, onset times, held seconds and error tags survived. The existing performance history keeps 20 records per song and difficulty. Individual PracticeNoteResult rows retain onset classifications. Hold evidence is in performance history.
6. [Course](docs/library-verification/adaptive/adapt-course.png) — initial clean setup failed with 404 because the empty schema lacked published units. After the Section 1 seed above, reload showed Unit 1 available and 0/2 passed. Studio did not grant Course completions.
7. Separate Perform regression with laptop keys — omit G4, then practise just G4. [Official 75%](docs/library-verification/adaptive/perform-official.png) → [local 100%](docs/library-verification/adaptive/perform-focused.png) → [Retry full phrase](docs/library-verification/adaptive/perform-retry.png). Before the fix Perform posted focused runs as official sessions. The test observed only one session POST and one note-results POST. GET /students/me/sessions stayed identical across the drill. No drill recording or submission is offered.

At the previous checkpoint the session-create endpoint shared song visibility checks and refused audio preview credit. Tested with a peer (404), audio owner (409) and MIDI owner (201) through FastAPI TestClient. The running preview backend was left alone. That run still used client-supplied session accuracy, the 20-record retention window, separate Perform hold storage, real instruments and live storage. The browser run used the right hand only for this adaptive checkpoint.

## Server-scored Studio assignments · 19 December 2026

- [x] Practice and Perform post one full attempt to `/api/v1/practice/score`. Send song, matching mission and segment IDs, a fresh attempt UUID, ordered presses in seconds from count-in end, optional holds, tempo scale and assignment ID when applicable. The server rebuilds reference events, checks visibility and MIDI acknowledgement, scores, and saves the session and note evidence. A repeat of the same recent attempt returns the session. Changed events with its ID get 409. Legacy totals to POST `/students/me/sessions` get 422. Mission completion cannot override accuracy.
- [x] Disposable Chrome accounts, Vite 5188 and FastAPI 8196, fresh local storage directory and isolated SQLite copy. Seed Ode to Joy and assign Phase 1. Student /classes → Ensemble → Practice Song → /studio/:songId → Play now. At 72 BPM play D D (skip F) G G F D S **on the laptop keyboard**, corresponding to E4 E4 (omit F4) G4 G4 F4 E4 D4. Continue returns to Classes. Teacher /teacher/assignments → select task → Grade / Feedback → 91 → Submit Grade. Student /classes → reload. Repeat with a new task via Perform → Start and teacher Listen to performance.
- [x] [Practice](docs/library-verification/official/official-score.png) → [teacher](docs/library-verification/official/official-teacher.png) → [reload](docs/library-verification/official/official-graded.png). [Perform](docs/library-verification/official/perform-score.png) → [playback](docs/library-verification/official/perform-teacher.png) → [reload](docs/library-verification/official/perform-graded.png). Each stored 8 distinct transcription note IDs, one miss, 87.5% (rounded to 88%) and separate grade 91. Maximum absolute matched onset deltas were 10 ms in Practice and 60 ms in Perform. Chrome with --disable-audio-output produced a 96,194-byte recording. Teacher playback advanced 0.475 s. The default headless audio clock stalled at 5 ms. Verified zero-byte recording disables Continue and Restart recording starts a new take. No physical audio claim.
- [x] [Practise this mistake](docs/library-verification/official/practice-drill.png) → Play now → Retry full phrase returned to the full phrase. The E4 F4 G4 drill at 54 BPM earned 100% locally with matched holds. Observed one scoring POST for the original run, no second score, session creation or submission during the drill.
- [x] Repeated attempts revealed an adaptive review 500 once enough evidence accumulated. Restored sequence_index on corrected seed notes. POST /api/v1/practice/adaptive now returns 200 after three full-speed sessions and in the signed-in rerun.
- [x] Frontend npm run build passed. Backend 73 passed with 65 warnings in the disposable test database, including invalid and missing input, review gates, conflicting attempts, peer sessions, wrong assignment, repeat submission, student grading denial, class ownership and removed membership. From backend run

```sh
venv/bin/python -m pytest -q tests/{test_student_progress,test_dashboard_flows,test_audio_import,test_classroom_permissions,test_teacher_views,test_teacher_api,test_security_fixes}.py app/tests/unit/{test_song_session_coach,test_practice_alignment,test_practice_session_persistence,test_practice_session_service,test_song_note_link,test_section_one_seed,test_student_summary,test_assignment_audio}.py
```

- [ ] Evidence is retained for the latest 20 attempts per song and difficulty. Older unsubmitted performances require replay. For durable late submissions add a backend/alembic migration linking session to assignment and mission with immutable event evidence and attempt identity. Assignments currently identify song and hand phase, without a specific required phrase or minimum tempo. Events and review acknowledgements are client reports. They cannot establish a human performance or prove the audio matches. No regular database or preview server migration.

## Local recording storage check

Passed on a disposable SQLite copy with Chrome, Vite 5194, FastAPI 8199 and an empty loopback MinIO bucket. Docker Desktop ran the cached arm64 image reporting RELEASE.2025-09-07T16-13-09Z. Storage was removed after the test.

- Student /classes → Ensemble → Ode to Joy → Practice Song → Perform → Start → Continue. POST /students/me/assignments/:id/submit-audio returned 200. Teacher /teacher/assignments → reload → [Listen to performance](docs/library-verification/storage/perform-teacher.png) advanced 0.489 seconds using a virtual audio output. Grade 91 appeared [after the student's reload](docs/library-verification/storage/perform-graded.png).
- A separate client read the stored object. Its 96,194 bytes matched the owner's GET /teacher/submissions/:id/audio byte for byte. Response was private, no-store. Anonymous API 401, student 403, unrelated teacher 404, owner 200. Unsigned bucket listing and direct recording GET both returned 403. Submission JSON exposes availability without a storage key or public link. This checks a new private bucket. Existing bucket policies need their own review.
- With only the test container stopped, owner playback and a new upload returned 503. Studio showed the error. The new assignment stayed not_started without a session or object link. No disk fallback appeared. A separate regression covers failed replacement of an existing recording. If MinIO is unavailable at startup with MINIO_REQUIRED=true, restart the backend after service recovery. Local development retains disk fallback by default.

### Repeat the storage tests

Run from the project root with the backend venv installed, Docker running, the image already cached and port 19210 free. Use a fresh shell and a disposable local database. The app initializes storage at import. Export these variables before starting Python. The root credentials below are temporary and local to this container.

```sh
set -e
work=$(mktemp -d)
export DATABASE_URL="sqlite:///$work/storage.db" LOCAL_STORAGE_DIR="$work/fallback"
export MINIO_ROOT_USER=mx-test MINIO_ROOT_PASSWORD="$(openssl rand -hex 18)"
export MINIO_ENDPOINT=http://127.0.0.1:19210 MINIO_BUCKET="mx-test-$(openssl rand -hex 4)"
export MINIO_REQUIRED=true MINIO_SECURE=false
image=sha256:14cea493d9a34af32f524e538b8346cf79f3321eff8e708c1e2960462bd8936e
cid=$(docker run --pull=never --rm -d -p 127.0.0.1:19210:9000 -e MINIO_ROOT_USER -e MINIO_ROOT_PASSWORD -e MINIO_BROWSER=off -e MINIO_UPDATE=off "$image" server /data)
trap 'docker stop "$cid" >/dev/null' EXIT
curl --retry 10 --retry-all-errors --retry-delay 1 -fsS "$MINIO_ENDPOINT/minio/health/live"
cd backend
RUN_LOCAL_MINIO=1 venv/bin/python -m pytest -q tests/{test_minio_storage,test_teacher_views,test_dashboard_flows,test_classroom_permissions}.py app/tests/unit/{test_local_storage,test_assignment_audio}.py
```

28 passed, 49 warnings. For another architecture set image to the local ID of a compatible MinIO server. The command runs API, storage and permission tests. The signed-in browser and stopped-container checks above were separate runs.

## Production-build dry run · disposable local services

**Essential paths passed locally.** The Vite production bundle on 127.0.0.1:5197 used FastAPI on 8207 with production settings, PostgreSQL 16 plus pgvector, Redis 7, a Celery 5.4 solo worker and a private MinIO container. Celery inspect ping returned pong. Ollama was deliberately unavailable. Coach explanations fell back to deterministic evidence. No inference or queued transcription job was tested here.

1. Fresh schema reached r9e0f1a2b3c4, then Section 1 and song seeds ran. Plain PostgreSQL lacked vector. The fresh pgvector installation exposed UUID/text foreign key mismatches in a0d09cad9ea9 and e5f6a7b8c9d0. Both now use ConditionalUUID, retaining SQLite's 36-character representation. Historical edits only affect databases applying those revisions. No existing data upgrade or rollback was exercised.
2. Register a fresh student, sign in, select Student → beginner → no piano → 10 minutes. Dashboard after reload showed 0/10, built-in piano guidance and Start Unit 1. Complete Middle C with the on-screen keyboard and staff exercise. Observed 1000/1000 and 25 XP. Reload /course → Continue opened /course/lessons/s1-u1-song.
3. Using the same learner, set up a teacher, class, enrollment and Phase 1 Ode to Joy assignment through the authenticated API. Sign in with both roles in separate browsers. Student /classes → Ensemble → Practice Song → Perform → Start. Play E4 E4 (skip F4) G4 G4 F4 E4 D4 at 72 BPM using laptop keys. [Continue](docs/library-verification/dry-run/perform-score.png) uploaded 96,194 bytes. Teacher /teacher/assignments → reload → assignment → [Listen to performance](docs/library-verification/dry-run/perform-teacher.png) advanced 0.466 s, then grade 91. [Student reload](docs/library-verification/dry-run/perform-graded.png) confirmed 91.
4. Independently open /library → Ode to Joy → Continue learning → Meet the Song — the Hook → Practice → Play now. Repeat the same omission. [Score and coaching](docs/library-verification/dry-run/practice-library.png) identified F4. SQL confirmed two 87.5% sessions, each with eight distinct reference IDs and one miss. Only the assignment had the manual grade.
5. OPTIONS /auth/login from the built origin returned 200, another port returned 400. Blank SECRET_KEY and an origin containing /login failed startup with field-specific instructions. /health/live and /health/ready returned 200 with required dependencies online. After stopping MinIO, readiness returned 503 with recovery guidance while liveness remained responsive. Readiness checks the submission schema and required bucket availability, not the entire migration history or write permissions. Redis and Ollama failures are reported as degraded. Check the worker separately.

### Repeat locally

Use a dedicated Bash shell from the checkout root. Requires local Docker images, the existing Python 3.12 backend venv and installed frontend packages. This run used a temporary overlay for the two missing backend requirements. Use a new working directory every run and keep the generated credentials private. Do not source the environment into a regular preview shell.

```bash
set -e
work=$(mktemp -d)
backend/venv/bin/python -m pip install --target "$work/deps" psycopg2-binary 'celery>=5.4,<5.5'
umask 077
cat > "$work/env" <<ENV
set -a
PYTHONPATH=$work/deps
ENVIRONMENT=production
DEBUG=false
FRONTEND_ORIGIN=http://127.0.0.1:5197
VITE_API_URL=http://127.0.0.1:8207
SECRET_KEY=$(openssl rand -hex 32)
POSTGRES_PASSWORD=$(openssl rand -hex 16)
DATABASE_URL=postgresql+psycopg2://postgres:\$POSTGRES_PASSWORD@127.0.0.1:15473/postgres
REDIS_URL=redis://127.0.0.1:16473/0
CELERY_BROKER_URL=\$REDIS_URL
CELERY_RESULT_BACKEND=redis://127.0.0.1:16473/1
OLLAMA_HOST=http://127.0.0.1:19473
MINIO_ENDPOINT=http://127.0.0.1:19474
MINIO_REQUIRED=true
MINIO_SECURE=false
MINIO_BUCKET=mx-test-dry
MINIO_ROOT_USER=mx-dry
MINIO_ROOT_PASSWORD=$(openssl rand -hex 16)
LOCAL_STORAGE_DIR=$work/storage
set +a
ENV
source "$work/env"
pg=$(docker run --pull=never --rm -d -p 127.0.0.1:15473:5432 -e POSTGRES_PASSWORD pgvector/pgvector:pg16)
cache=$(docker run --pull=never --rm -d -p 127.0.0.1:16473:6379 redis:7-alpine)
objects=$(docker run --pull=never --rm -d -p 127.0.0.1:19474:9000 -e MINIO_ROOT_USER -e MINIO_ROOT_PASSWORD -e MINIO_BROWSER=off -e MINIO_UPDATE=off minio/minio:latest server /data)
until docker exec "$pg" pg_isready -U postgres >/dev/null; do sleep 1; done
curl --retry 10 --retry-all-errors --retry-delay 1 -fsS "$MINIO_ENDPOINT/minio/health/live"
cd frontend
npm run build -- --outDir "$work/dist"
node_modules/.bin/vite preview --outDir "$work/dist" --host 127.0.0.1 --port 5197 --strictPort & web=$!
cd ../backend
venv/bin/python -m alembic upgrade head
venv/bin/python -m app.db.seed_section_one
venv/bin/python -m app.db.seed_notes
venv/bin/python -m celery -A app.celery_app worker --pool=solo --concurrency=1 --loglevel=warning >"$work/worker" 2>&1 & worker=$!
venv/bin/python -m uvicorn main:app --port 8207 --host 127.0.0.1 >"$work/api" 2>&1 & api=$!
curl --retry 10 --retry-all-errors --retry-delay 1 -fsS http://127.0.0.1:8207/health/ready
venv/bin/python -m celery -A app.celery_app inspect ping
ENVIRONMENT=test venv/bin/python -m pytest -q tests/{test_health,test_security_fixes,test_dashboard_flows,test_student_progress,test_teacher_views,test_classroom_permissions}.py app/tests/unit/{test_assignment_audio,test_local_storage}.py
```

34 focused tests passed with 55 warnings using pytest's separate migrated SQLite fixture. Run the browser steps above on the live disposable PostgreSQL stack. Clean up only the processes and containers created in this shell.

```bash
kill "$web" "$worker" "$api"
docker stop "$objects" "$cache" "$pg"
```

**Beta and manual gates.** Keep unverified recordings preview-only. Use checked seeds or reviewed MIDI for scoring. Physical USB MIDI still needs a device test. Select MIDI in Studio, hold C4 E4 G4 together, release in reverse, disconnect and reconnect. Check exact pitches, independent releases, no stuck keys and laptop fallback. For acoustic input select melody-only mic, deny then retry permission, play isolated C4 D4 E4 E4 with silence between attacks, and verify the repeated note, octave and absence of chord or physical hold grades. No physical device was tested. Existing data migration, production TLS, external login and real recording accuracy remain open.

## Populated upgrades and recovery

**Passed on disposable PostgreSQL 16 with pgvector and SQLite. Downgrade loses data.** Only synthetic records and the migration chain in backend/alembic were used. The regression rebuilds each revision with the corrected UUID definitions, saves a backup, restores into a different database and continues from that restored database. These are constructed historical schemas, not snapshots of customer installations. The former PostgreSQL text-to-UUID foreign keys prevented a clean installation. Already-stamped, manually modified schemas need inspection before upgrade. Editing a historical revision does not rerun it on an existing installation.

| Restored revision | Data and checks |
| --- | --- |
| b7c8d9e0f1a2 before a0d09cad9ea9 | Two users, one each of song, teacher lesson, classroom, membership, assignment and progress at 42%. Upgraded through the session and submission tables to d4e5f6a7b8c9. |
| d4e5f6a7b8c9 before e5f6a7b8c9d0 | Added one 87.5% session and one graded submission (91). Kept an existing six-character invitation code. The classroom migration previously regenerated every code. It now fills missing or blank codes. An undated session previously crashed the k2d3e4f5a6b7 backfill. It now retains the score without inventing a practice day. |
| q8d9e0f1a2b3 immediately before head | Linked the session, individual recipient, grade, synthetic WebM object reference, one note result (+17 ms), question and teacher reply. All ten populated application tables (11 rows) matched after upgrading to r9e0f1a2b3c4. Verified identity joins, foreign key definitions and rejection of a nonexistent session link. SQLite also passed foreign_key_check. |
| r9e0f1a2b3c4 | The migration converted the question and reply into one thread with the correct authors. Added a third message. Compared all seeded rows, thread IDs, messages and Alembic version against an independent restore. |

**Recovery decision.** Quiesce writers and workers. Keep the previous application build and a matching database and recording-store snapshot. Restore the database into a separate empty target and verify relationships, counts and object availability before switching connections. PostgreSQL tests used pg_dump -Fc, createdb and pg_restore --exit-on-error. SQLite used the online backup API. In each disposable source, downgrading head to q8d9e0f1a2b3 dropped both thread tables. Re-upgrade reconstructed only two legacy messages. The restored copy retained all three including the follow-up and its UUID. A reverse migration therefore cannot serve as the recovery plan. Earlier reversals were inspected only. Reversing e5f6a7b8c9d0 removes the session link and archival fields. Reversing a0d09cad9ea9 drops sessions, submissions and mastery fields. Historical backup checks cover the recording reference only. No object-store snapshot restore, concurrent writes or production cutover was tested.

### Repeat the regression

From backend, use the existing test venv with psycopg2-binary and a locally cached pgvector/pgvector:pg16 image. The opt-in PostgreSQL test creates its own loopback container on a random port and stops it on exit. Without RUN_PGVECTOR_UPGRADE the PostgreSQL case skips. No existing database URL is required.

```bash
export MINIO_ENDPOINT=http://127.0.0.1:1 MINIO_ROOT_USER=mx-local MINIO_SECURE=false MINIO_BUCKET=mx-test-up
export MINIO_ROOT_PASSWORD="$(openssl rand -hex 16)" LOCAL_STORAGE_DIR="$(mktemp -d)"
RUN_PGVECTOR_UPGRADE=1 venv/bin/python -m pytest -q tests/test_upgrade_recovery.py tests/test_practice_days.py tests/test_migrations.py tests/test_course_runs_migration.py
```

Observed 11 passed, 8 warnings in 23.74 seconds. The run used the previous dry run's temporary Python dependency overlay.

### Signed-in teacher and student follow-up

Separate disposable production-like stack using the built frontend. Synthetic registrations used the API. Both users signed in and chose their roles through onboarding. The first dashboard request for Course returned 404 until Section 1 was seeded. Include both seeds from the dry run above.

1. Teacher /teacher/classes → Create Classroom → open class → Add Student → enter student email → Add to Class → reload. [Roster](docs/library-verification/upgrade/roster.png) retained the student.
2. New Assignment → Whole class → Ode to Joy by Ludwig van Beethoven → Phase 1 → [Create & Assign](docs/library-verification/upgrade/assigned.png). Student /classes → open class → Practice Song → Perform → play the hook with F4 omitted → Continue. Upload returned 200 for 96,194 bytes.
3. Teacher /teacher/assignments → reload → open work → [Listen to performance](docs/library-verification/upgrade/teacher.png) advanced 0.493 seconds on a virtual output. Grade / Feedback → 91 → Submit Grade. [Student reload](docs/library-verification/upgrade/graded.png) and SQL confirmed grade 91, 87.5% automatic accuracy and a linked recording.
4. Reopen class → New Assignment → [select the individual student](docs/library-verification/upgrade/individual.png) → Create & Assign. Student saw Practice Song after reload. SQL confirmed a targeted, not_started assignment. No second submission or second-student browser isolation check in this run.

External checks remain open. Test simultaneous held notes, reverse key release and hot-plugging on a physical USB MIDI keyboard. Test permission recovery, repeated pitches, noise and latency with an actual microphone and acoustic piano in melody-only mode. For public use, verify HTTPS on the owned domain, the production API origin and CORS. Google sign-in needs an authorized JavaScript origin and matching VITE_GOOGLE_CLIENT_ID at build time and GOOGLE_CLIENT_ID for API token verification. Verify new login and existing-account linking with a test Google account. No public domain or OAuth credentials were used.

## Mixed-song melody · preview only

**Passed locally** on a separate production frontend build at 5227 and FastAPI at 8227 with a disposable SQLite student. No commercial song audio was fetched. These checks supersede earlier mixed-upload observations for new imports.

1. Sign in → Library → search Ode to Joy → Verified teaching excerpt → Use this song → Start learning → Studio. Searching Baby by Justin Bieber produced a [metadata listing](docs/library-verification/mixed/listing.png) with no verified arrangement. Title and artist identify the listing only. The legacy import now rejects YouTube metadata and .yt/.json uploads. No notes from the listing were evaluated.
2. Upload recording or MIDI → select the original Copper Rain WAV with piano-only off → POST /api/v1/import/audio → [Studio → Listen first](docs/library-verification/mixed/playing.png). The eight stored pitches were A4 C5 B4 B4 G4 F4 A4 E4. Both B4 attacks survived at 1.5093 and 2.0085 s, followed by a 0.9056 s gap after release. [Piano-only control](docs/library-verification/mixed/piano-control.png) on the same mix created a separate 34-note preview.
3. Upload Paper Kites → [first phrase](docs/library-verification/mixed/long-first.png) → Next through [phrase seven](docs/library-verification/mixed/long-last.png) → Previous to [phrase two](docs/library-verification/mixed/long-second.png) → Listen first. All 53 detected events were paged. Graded practice stayed disabled. [Web Audio schedule](docs/library-verification/mixed/timing.csv) compares persisted times with distinct browser buffer start/stop calls, normalized to the first attack per phrase. Maximum relative onset errors were 9.90 and 14.33 ms respectively. Stops included the sampler's 300 ms release tail. This measures scheduling only.

### Original paired WAV and lead MIDI

Lantern Lane was used for development. The remaining four are distinct held-out compositions. Harbor Glass and Paper Kites use a plucked sound with competing arpeggios. The others use synthetic formants. All include bass, pad and percussion. All selected the Demucs other stem. The previous torchcrepe path matched zero of seven attacks on Lantern Lane. A strongest-bin trial followed the second harmonic. The new instrumental branch uses gated YIN for the fundamental. The vocal branch remains unchanged. BP means Basic Pitch on the entire mix via the separate piano option. Accompaniment counts as extra against the lead-only reference.

Each triplet is precision/recall/F1. Attack requires the correct MIDI pitch within 50 ms. Release additionally requires offset within the larger of 50 ms or 20% of reference duration. MAE is attack/release in ms for attack matches. Drift is last minus first signed matched onset error in ms. Repeats require both attacks. Clear rests exclude 50 ms at each edge of gaps ≥500 ms. BPM shows reference → estimate.

| Piece · notes · BPM | Path | Attack | Release | Extra | MAE | Drift | Repeats | Clear rests |
|---|---|---|---|---:|---|---:|---|---|
| Lantern Lane · 7 · 100→99 | BP | .123/1/.219 | .088/.714/.156 | 50 | 5.8/108.4 | −4.4 | 1/1 | 0/1 |
| | YIN | 1/1/1 | 1/1/1 | 0 | 7.6/5.9 | +4.6 | 1/1 | 1/1 |
| Copper Rain · 8 · 120→123 | BP | .235/1/.381 | .206/.875/.333 | 26 | 6.4/56.3 | −4.4 | 1/1 | 0/1 |
| | YIN | 1/1/1 | 1/1/1 | 0 | 11.1/3.7 | +4.7 | 1/1 | 1/1 |
| Harbor Glass · 8 · 112→112 | BP | .167/1/.286 | .125/.75/.214 | 40 | 7.5/52.9 | −6.9 | 1/1 | 0/1 |
| | YIN | .889/1/.941 | .778/.875/.824 | 1 | 3.5/67.2 | +2.1 | 1/1 | 1/1 |
| Window Ferry · 7 · 84→83 | BP | .123/1/.219 | .053/.429/.094 | 50 | 4.7/172.3 | +6.5 | 1/1 | 0/2 |
| | YIN | 1/1/1 | 1/1/1 | 0 | 6.6/3.3 | −7.7 | 1/1 | 2/2 |
| Paper Kites · 40 · 88→89 | BP | .177/1/.301 | .164/.925/.278 | 186 | 7.5/58.4 | −27.9 | 4/4 | 0/11 |
| | YIN | .642/.850/.731 | .264/.350/.301 | 19 | 5.6/289.6 | +4.5 | 2/4 | 11/11 |
| Holdout pooled · 63 | BP | .173/1/.294 | .145/.841/.248 | 302 | | | 7/7 | 0/15 |
| | YIN | .740/.905/.814 | .468/.571/.514 | 20 | | | 5/7 | 15/15 |

**Release held.** Across ten imports the raw, saved and full-performance lesson pitch/start/end triples agreed within 2 µs. Errors began in transcription. Paper Kites lost six attacks and only 14/40 matched through release. Decaying leads can split into octave or backing pitches. The learner grader was unchanged. Use reviewed MIDI for graded practice. Real vocals, real mixed performances, dependency fallback and existing cached imports remain unverified.

### Reproduce locally

Run from backend with the existing audio environment and cached htdemucs weights. The benchmark uses an in-memory DB and a temporary stem cache. Separation can vary between runs.

```sh
work=$(mktemp -d)
export PYTHONPATH=. OMP_NUM_THREADS=1 HF_HUB_OFFLINE=1
export MINIO_ENDPOINT=http://127.0.0.1:1 MINIO_ROOT_USER=mx-local MINIO_ROOT_PASSWORD="$(openssl rand -hex 16)" MINIO_SECURE=false MINIO_BUCKET=mx-test-mix LOCAL_STORAGE_DIR="$work/local"
venv/bin/python app/tests/benchmarks/mixed_melody.py "$work/mixes"
venv/bin/python -m pytest -q tests/{test_audio_import,test_search_limit,test_security_fixes}.py app/tests/unit/{test_song_note_link,test_learnable,test_melody_processor,test_importers,test_source_discovery}.py
cd ../frontend
VITE_API_URL=http://127.0.0.1:8227 npm run build -- --outDir "$work/dist"
```

46 tests passed with 18 warnings. TypeScript and Vite production build passed. Browser checks used temporary automation.

Files touched in this checkpoint include this checklist, the linked evidence under `docs/library-verification/mixed/`, and

- `backend/app/api/import_song.py`, `backend/app/api/songs.py`, `backend/app/services/music_engine/melody_extractor.py`
- `frontend/src/components/Library/SongDetailModal.tsx`, `frontend/src/views/Upload.tsx`, `frontend/src/views/Studio.tsx`
- `backend/tests/test_audio_import.py`, `backend/app/tests/unit/test_melody_processor.py`, `backend/app/tests/unit/test_song_note_link.py`
- `backend/app/tests/benchmarks/mixed_melody.py`, `backend/app/tests/benchmarks/recorded_piano.py`

## Full mixed recordings · local evaluation only

**Release held.** Only the vocal import register changed. Models and grading stayed unchanged. These are two full independent recordings, outside the five synthetic compositions. No tuning on either track. The synthetic 81.4% note-onset F1 cannot be compared directly to a frame accuracy.

Used R. Bittner et al., *MedleyDB*, ISMIR 2014. The [official two-track sample](https://zenodo.org/records/1438309) is marked open, CC BY-SA 4.0. The [108-track subset](https://zenodo.org/records/2600333) is restricted and was not downloaded. Used the original stereo mixes and [official Melody2 labels](https://github.com/marl/medleydb/tree/master/medleydb/data/Annotations/Melody/Melody2) for local noncommercial evaluation. No recordings, stems or annotations belong in the project.

- Phoenix, *Scotch Morris*, traditional, 177.14 s. Acoustic guitar, flute and violin with bleed. Demucs selected other → YIN. 23,801 voiced and 6,715 unvoiced frames.
- Liz Nelson & Jennifer Davies, *Rainfall*, by Liz Nelson, 284.91 s. Layered singing and acoustic/electric guitars. 27,658 voiced and 21,422 unvoiced frames.

The benchmark calls the existing synchronous import decoder directly. Basic Pitch uses the piano switch on the full mix. For comparison with a single predominant melody, select the highest velocity active event per reference frame, using the last event for ties. The raw lead is the stem tracker's discrete notes before musical adjustments. Preview is the final import event list. No ground truth influences selection. mir_eval measures raw pitch accuracy within 50 cents on reference-voiced frames, voiced recall and false alarms on reference-unvoiced frames. Melody2 can switch sources. An unvoiced frame means no annotated melody, even when accompaniment sounds. Frame labels cannot establish key-down or key-up times, so no inferred attack, release or repeated-note F1.

| Recording | Output | Events | Raw pitch accuracy | Voicing recall | Voicing false alarm |
|---|---|---:|---:|---:|---:|
| Scotch Morris | Basic Pitch | 2478 | 67.64% | 99.62% | 93.00% |
| Scotch Morris | YIN raw and preview | 562 | 13.00% | 85.20% | 62.35% |
| Rainfall | Basic Pitch | 3285 | 33.03% | 99.66% | 97.96% |
| Rainfall | torchcrepe raw | 194 | 26.06% | 33.66% | 4.86% |
| Rainfall | Previous preview | 229 | 0.00% | 36.60% | 8.37% |
| Rainfall | Corrected preview | 229 | 25.20% | 36.60% | 8.37% |

**What failed.** On Scotch Morris, YIN was one octave low on 4,771 voiced frames and two low on 4,035. From 122.607 to 123.072 s it filled 67/80 unvoiced frames with E3 and C3. Basic Pitch filled 80/80. A fresh separation gave 13.07% pitch accuracy. On Rainfall, Demucs selected vocals → torchcrepe. The preview filled 168/281 unvoiced frames at 136.876–138.507 s. Basic Pitch sounded through all 2,221 frames of the 178.434–191.327 s gap. Loudest-event Basic Pitch also had more false alarms than the current lead on each of the five synthetic tracks. No model switch.

**Isolated fix.** Replaying the identical full-track raw events through the previous vocal processing reproduced the old output. The C4–C6 arrangement constraint had raised every Rainfall event by 12 semitones. For new vocal imports, use the full piano range (MIDI 21–108). All 229 pitches moved down one octave with unchanged timing. Replaying the captured instrumental notes produced unchanged results. Lead cache version 2.1 avoids reusing the old import on a new upload. Existing songs are untouched. Vocal quantization, short-note adjustment, leakage filtering and gap filling remain. Rainfall was used to diagnose this fix, so another independent vocal recording is needed to evaluate generalization.

**Signed-in check.** A disposable student on 5227 → 8227 signed in, completed onboarding, chose the 36–48 s Rainfall excerpt at /upload, then opened /studio/:songId → Listen first. This was a new separation and vocal decode. The preview showed D3, A3 and B3, with scoring disabled. All 39 persisted note pitches, starts and durations matched the full lesson within 1 µs. The first eight Web Audio starts were within 11 ms relative to the first attack, with a 300 ms sampler tail. On this excerpt only, pitch accuracy was 62.24%, recall 92.39%, false alarms 50.47%. The servers were stopped. No sample files are included.


### Reproduction

Run from backend with existing audio dependencies and cached htdemucs weights. Keep the official sample outside the checkout. Verify archive MD5 `dbb5b4ff5122233915d04cab4486ead1` before extracting. The packaged Melody2 arrays matched the public annotation repository exactly on both tracks. These commands use the sample archive itself. Demucs can vary slightly between separations.

```sh
work=$(mktemp -d)
export PYTHONPATH=. OMP_NUM_THREADS=1 HF_HUB_OFFLINE=1
export MINIO_ENDPOINT=http://127.0.0.1:1 MINIO_ROOT_USER=mx-local MINIO_ROOT_PASSWORD="$(openssl rand -hex 16)" MINIO_SECURE=false MINIO_BUCKET=mx-test-mix LOCAL_STORAGE_DIR="$work/local"
for id in Phoenix_ScotchMorris LizNelson_Rainfall; do
  tar -xzOf "$ARCHIVE" "MedleyDB_sample/Audio/$id/${id}_MIX.wav" > "$work/$id.wav"
  tar -xzOf "$ARCHIVE" "MedleyDB_sample/Annotations/Melody_Annotations/MELODY2/${id}_MELODY2.csv" > "$work/$id.csv"
  venv/bin/python app/tests/benchmarks/mixed_frames.py "$work/$id.wav" "$work/$id.csv"
done
venv/bin/python -m pytest -q tests/test_audio_import.py app/tests/unit/{test_melody_processor,test_learnable,test_song_note_link}.py
```

32 focused tests passed with 14 warnings. The benchmark checks velocity overlap, end-exclusive release and mix/label duration alignment. The five mixed_melody.py cases also retained all earlier onset and release scores.

## Source comparison and MIDI fallback

**Offline only.** Production tracking, thresholds, vocal register fix, review checks and grading are unchanged. No music data or weights were added. RPA, recall and false alarm below are percentages on the same reference frames and follow the Melody2 protocol above. Zero output gives zero recall and zero false alarms.

| Full recording | Signal or method | Events | RPA | Recall | False alarm |
|---|---|---:|---:|---:|---:|
| Rainfall | torchcrepe directly on mix | 0 | 0 | 0 | 0 |
| Rainfall | torchcrepe on Demucs vocals | 194 | 26.06 | 33.66 | 4.86 |
| Rainfall | torchcrepe on recorded lead stem 01 | 309 | 40.96 | 53.03 | 9.45 |
| Scotch Morris | Basic Pitch, strongest active event per frame | 2478 | 67.64 | 99.62 | 93.00 |
| Scotch Morris | Basic Pitch, whole nonoverlapping events | 743 | 59.39 | 88.25 | 71.36 |

The two recordings are diagnostic. The [MedleyDB sample](https://zenodo.org/records/1438309) identifies Rainfall stem 01 as melody. The same CPU detector, 30 ms gap rule and zero semitone merge tolerance ran on each vocal signal before quantization. The separated row reuses the full raw run above. An isolated lead gained 14.90 points of RPA over separated vocals but missed 46.97% of voiced frames. Separation, other singers and source selection all affect this comparison. Melody2 can follow different sources, so the difference cannot be attributed solely to separator artifacts.

The offline line selector accepts intact events in descending velocity order, skipping overlaps. It never shifts octave, changes endpoints, bridges gaps or merges touching attacks. It still kept two B4 attacks followed by C3 across 79/80 unvoiced frames at 122.607–123.072 s. Removing overlaps alone does not identify the lead.

### Independent real solo voices

Used the first three numeric IDs from [Bittner et al., vocadito](https://zenodo.org/records/5578259), CC BY 4.0, archive MD5 `e066b6e1b977c77fe509155b53b9b2b2`. These are unmodified solo recordings by two singers (S1, S2, S1). They check detection and note selection only. No independent polyphonic instrumental holdout was run. No tuning on these files.

| ID | Method | RPA / recall / false alarm (%) | Attack F1 A1 / A2 | Attack + release F1 A1 / A2 |
|---|---|---|---|---|
| 1 | Basic Pitch | 83.36 / 96.05 / 17.26 | .457 / .511 | .194 / .311 |
| 1 | Whole events | 82.29 / 93.74 / 16.49 | .494 / .552 | .215 / .344 |
| 1 | torchcrepe | 0 / 0 / 0 | 0 / 0 | 0 / 0 |
| 2 | Basic Pitch | 88.21 / 95.36 / 4.08 | .437 / .456 | .214 / .228 |
| 2 | Whole events | 85.62 / 92.43 / 4.08 | .476 / .490 | .226 / .232 |
| 2 | torchcrepe | 64.86 / 75.03 / 8.96 | .406 / .383 | .250 / .226 |
| 3 | Basic Pitch | 82.28 / 94.29 / 21.38 | .600 / .528 | .385 / .336 |
| 3 | Whole events | 80.10 / 92.02 / 20.73 | .655 / .577 | .431 / .360 |
| 3 | torchcrepe | 22.89 / 28.60 / 0.65 | .328 / .357 | .295 / .321 |

Each human annotation is scored separately using mir_eval with 50 cents, 50 ms onset and max(50 ms, 20% of duration) offset tolerances. Pooled A1/A2 attacks improved from .485/.494 to .529/.536 F1 for the whole-event selector. Releases improved from .250/.285 to .276/.308. It reduced predictions from 325 to 256 but lost 7/8 true attacks for A1/A2 respectively. Pitch accuracy fell on all three. On a second direct run of ID 1, zero of 3,322 detector frames reached the existing 0.5 voicing threshold. No pitch groups reached the 100 ms duration filter. Next compare periodicity on additional independent low-register singers and test independent multitrack material before reconsidering a switch.

Run from backend with the environment above and local files. Set MIX, LEAD and VOCALS to the full Rainfall WAV, original STEM_01 WAV and Demucs vocals.wav respectively. Set each CSV to its corresponding Melody2 file. The selector self-check covers a touching repeated pitch, a gap and an overlapping bass event.

```sh
venv/bin/python app/tests/benchmarks/source_melody.py "$RAINFALL_CSV" "$MIX" "$LEAD" "$VOCALS"
venv/bin/python app/tests/benchmarks/source_melody.py "$SCOTCH_CSV" "$SCOTCH_MIX"
venv/bin/python app/tests/benchmarks/source_melody.py "$VOCADITO_ZIP"
```

### Signed-in fallback · passed

Production frontend build (tsc and Vite with warnings), separate local services 5227/8227, fresh migrated disposable SQLite and a new student. The existing importer stores recordings under Transcribed and MIDI under Imported. It does not replace the recording in place. An existing import owned by that user with matching title and composer can be updated.

1. Sign in → [Upload](docs/library-verification/correction/entry.png) → Preview recording → original Copper Rain WAV → [Studio draft](docs/library-verification/correction/draft.png). Audio POST returned 200. Practice disabled.
2. Import corrected MIDI as a separate song → Import MIDI or MusicXML → matching Copper Rain MID → [review](docs/library-verification/correction/review.png). Commit returned 200 with a distinct song ID. All eight full-performance MIDI pitches, starts and durations matched the original MIDI within 10 µs.
3. Listen first → Notes sound right → [Practice](docs/library-verification/correction/corrected.png). Reload required review again. Reopening the audio URL kept Practice disabled without a confirmation button. No score was submitted. Both temporary services stopped.

Changed files for this check are this checklist, the linked original-fixture screenshots, `backend/app/tests/benchmarks/source_melody.py`, `frontend/src/views/Upload.tsx`, `frontend/src/views/Upload.module.css` and `frontend/src/views/Studio.tsx`.

## Vocal pitch and note detection · singer holdout

**Local evaluation only.** [vocadito](https://zenodo.org/records/5578259) by Rachel Bittner, Katherine Pasalo, Juan José Bosch, Gabriel Meseguer Brocal and David Rubinstein, CC BY 4.0. No recordings, lyrics, source annotations or model weights are included. [Per-track counts](docs/vocal-holdout.csv) contain derived measurements only. The archive and intermediate signals stay outside the project.

- Diagnosis used all tracks by S1 and S2 (1, 2, 3 and 8). Final comparison used the other 36 tracks, S3–S29. Raw audio is unaccompanied singing. These measurements exclude separation, song import adjustments and learner scoring.
- Baseline is the existing CPU torchcrepe tiny Viterbi path, 32.70–2093 Hz, periodicity threshold 0.5. The range control changes only its search bounds to 65–1047 Hz. This control was added after the ID 1 diagnosis, before comparing any held-out scores. The alternate is librosa pYIN with the same 65–1047 Hz range, native voiced flag, 2048-sample frame and default transition settings. Both bounds include every positive reference frequency here. This does not establish coverage for other repertoire.
- All three use 16 kHz audio and a 10 ms hop. Measure at the nearest detector frame to each reference timestamp. Raw pitch accuracy counts estimates within 50 cents divided by all voiced reference frames. Recall counts any voiced estimate on those frames. False alarms count detected voice on reference-unvoiced frames divided by all unvoiced frames. Post-segmentation scores render the resulting MIDI pitches over their original detected intervals.
- Identical note conversion uses the existing hysteresis, up to 30 ms between fragments of the same pitch, and a 100 ms minimum after merging. The two musicians' note annotations A1 and A2 remain separate. One-to-one mir_eval matches use 50 cents and 50 ms. Release also requires offset error within 50 ms or 20% of duration, whichever is larger. Pooled F1 is twice matches divided by the sum of estimated and reference note counts.
- Quiet notes are the bottom quartile per clip and annotator by median 40 ms RMS during the annotated note. This measures relative recorded level, not intentional singing dynamics. One A2 note on ID 7 lasts 1.45 ms between frame timestamps, so its level uses the nearest frame. For repeats, both adjacent attacks must match independently when the rounded MIDI pitches are equal and the gap is at most 250 ms. Lyrics lack syllable timestamps. ID 17 separately tests a repeated-syllable vocalization.

### Why clip 1 went silent

The reference spans 107–202 Hz. On all 3,642 voiced frames the original tracker chose frequencies above 1,900 Hz before thresholding. Its 95th percentile voiced-frame periodicity was 0.00000214. Nothing cleared the 0.5 gate and no group reached the duration filter. Raising peak amplitude from 0.128 to 0.9 produced the same failure. Reducing clip 2 by 20 dB left its matched frame counts and note count unchanged. This rules out a simple gain fix on these controls.

With 65–1047 Hz bounds on ID 1, 3,552/3,642 voiced frames were correct, 131/2,080 rest frames were false alarms and 64 of 92 pitch groups survived segmentation. This isolates a decoding-range sensitivity on this example. It does not show that frequencies near 2 kHz were present in the recording or that every rejection has this cause.

### Results and decision

**Do not switch defaults.** The 36 held-out recordings contain 81,003 voiced frames and 41,310 unvoiced frames. RPA is raw pitch accuracy. All frame metrics are percentages. Post columns evaluate emitted notes before the later beat, key and duration adjustments. Note F1 columns are on a 0–1 scale and include pitch.

| Method | RPA | Recall | False alarm | Post RPA | Post recall | Post false alarm | Attack F1 A1 / A2 | Attack + release F1 A1 / A2 |
|---|---:|---:|---:|---:|---:|---:|---|---|
| Existing torchcrepe | 45.79 | 46.09 | 7.90 | 31.94 | 43.50 | 6.36 | .252 / .232 | .164 / .139 |
| pYIN | 88.33 | 98.94 | 56.44 | 67.33 | 95.95 | 49.55 | .397 / .381 | .214 / .199 |
| Same torchcrepe, 65–1047 Hz | 96.19 | 97.07 | 19.42 | 63.61 | 88.47 | 14.24 | .471 / .426 | .312 / .279 |

Averaging each singer equally gives RPA of 41.41%, 87.36% and 95.55%, respectively. The restricted search raised RPA on 26 singers and tied on one. Both note F1 measures improved on 25 singers and tied on two for each annotator. False alarms increased on 25 singers and tied on two. pYIN increased false alarms for all 27. Neither passed the rest-preservation condition.

| Method | RPA below G3 / G3 and higher | Quiet attack recall A1 / A2 | Both repeated attacks A1 / A2 | Groups → emitted notes |
|---|---|---|---|---|
| Existing | 23.86 / 55.01% | 17.15 / 17.52% | 8/295 and 10/278 | 1050 → 707 |
| pYIN | 85.31 / 89.59% | 30.64 / 37.85% | 8/295 and 9/278 | 2395 → 1839 |
| Restricted search | 93.31 / 97.41% | 36.99 / 41.12% | 30/295 and 32/278 | 2844 → 1684 |

Register uses the corpus mean MIDI pitch per track, with 11 clips below MIDI 55 and 25 at or above it. The original decoder estimated over 1,900 Hz on 43,164 voiced frames. Even ignoring the voicing gate it matched only 37,360 voiced frames vs 37,092 after the gate. Simply reducing the threshold cannot resolve the pitch errors.

The restricted tracker still lost 1,160 groups at the minimum duration filter. This count includes stray detections. ID 17 had 97.67% frame RPA under restricted search yet no method matched both attacks for any of the six A1 or five A2 repeated pairs. A next experiment should test independent onset and silence evidence on new singers before considering any production range change. This corpus is now evaluated. Reusing it for tuning would require new independent validation.

### Reproduce the comparison

From backend, set VOCADITO_ZIP to the official archive outside the checkout. CPU evaluation used torch 2.15.0, torchcrepe 0.0.24, librosa 1.0.1 and mir_eval 0.8.2. Seeds are track IDs. The extraction command below runs sequentially. For parallel extraction run one process per worker with worker numbers 1 through N and replace the final 1 with N. Score only once all workers finish. The measured run used separate batches for baseline/pYIN and the fixed-range and gain controls, consolidated here for replay.

```sh
work=$(mktemp -d)
export PYTHONPATH=. OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 MKL_NUM_THREADS=1 HF_HUB_OFFLINE=1
venv/bin/python app/tests/benchmarks/voice_holdout.py "$VOCADITO_ZIP" "$work" 1 1
venv/bin/python app/tests/benchmarks/voice_holdout.py "$VOCADITO_ZIP" "$work" > "$work/counts.csv"
venv/bin/python -m pytest -q tests/test_audio_import.py app/tests/unit/test_melody_processor.py
```

The CSV labels the existing tracker crepe, the fixed bounds range and the two gain controls gain. Filter split=holdout for the comparisons. Pool counts before division. Model confidence values are diagnostic and not comparable across detectors. The scoring checks for split isolation, false alarms and a missed repeated attack passed. Focused tests passed 17/17 with 14 warnings. No production change or new browser run. Automatic audio drafts remain ungraded.

### Pause-gate study · queued at product priority change

No gate selected, scored or shipped. The vocadito singers remain diagnostic only. The official [MIR-1K record](https://zenodo.org/records/3532216) restricts access. Identified an independent candidate from [VocalSet](https://zenodo.org/records/1442513) and [Annotated-VocalSet](https://zenodo.org/records/7061507), both CC BY 4.0. Only the archive directory ranges were inspected. Reserved the straight Row and Dona excerpts from f1–f3 and m1–m3 before inspecting results. Raw 1 and Extended 1 use the [transition-aware convention](https://www.mdpi.com/2076-3417/12/18/9257). No independent test audio fetched or scored. Diagnostic separation inputs prepared locally from Rainfall 120–165 s (mix, separated vocals, original lead). No note labels inferred from Melody2. Resume by fixing relative RMS and periodicity hysteresis plus onset-backed splits before scoring. Compare all three sources separately for frames and reserve timing claims for note labels. Combined backup recovery remains queued.

### Library audio draft → reviewed private phrase · passed for the original Copper Rain fixture

- Signed-in Chrome against a production frontend build on 5227 and isolated API on 8227 with fresh SQLite. Upload the original WAV at `/upload` → Studio `/studio/:id` → Edit phrase → `/song/:id/edit?phrase=1`. Practice disabled on the draft. Undo and Reset worked. Changed A4 to A3 with a 420 ms hold, deleted note 8 and added E4 at 4.50 s for 500 ms. [Audition](docs/library-verification/editor/hands-audition.png) scheduled browser audio in muted Chrome. No listening test.
- Save private copy stayed disabled until explicit review. POST `/api/v1/songs/{song_id}/corrections` returned 200 with a new private song ID. Studio required Notes sound right before Practice. The corrected events survived reload, including repeated B4s, the rest and edited times. Original events were unchanged and Practice stayed disabled there. A second signed-in student got 404 on both practice song IDs. This preserves the existing transcription and job, with no new archive of uploaded audio.
- Tested melody alone and separately chose Optional left-hand arrangement → Roots + fifths → Suggest left hand, edited a root and undid it. Eight melody notes retained alongside four suggested pairs. Right hand → Practice → Play now → automated mouse events on the virtual keys gave [8/8 and 100%](docs/library-verification/editor/hands-scored.png) from POST `/api/v1/practice/score` (200). Reviewed and opened Left hand and [Both hands](docs/library-verification/editor/hands-Both-hands.png) separately. Combined range triggered the laptop warning. No completed left or combined score tested.
- Max eight source attacks, 24 saved notes, 30 s and 10 s per hold. The optional bass is a proposed arrangement based on melody pitches, with up to four attacks at least two beats apart. No inference of the recording's harmony. Review confirms a personal practice target only.
- Backend `python -m pytest -q app/tests/unit/test_song_notes.py tests/test_audio_import.py` passed 9 with 14 warnings. Frontend `tests/noteEditor.test.ts` passed 4. `npm run build` passed with existing chunk and dynamic import warnings. Re-uploading byte-identical audio as another account hit the importer's existing HTTP 409 deduplication. Used a fresh disposable database for the second run. No migration or model change.

### LSTM next-pitch experiment · offline only

From backend with PyTorch installed (tested with 2.15.0), run `venv/bin/python -m app.tests.benchmarks.knowledge_tracing`. No database read or saved weights. The 16-unit LSTM shares parameters across skills. Feed `model.predict_next(history)` one learner's chronological `performance_history[song_id][difficulty]` list. Each observed (hand, MIDI pitch) has its own sequence. The output estimates pitch success on the next occurrence. Omit unseen skills and extra presses. A missed note is a failure. A correct pitch with a short hold stays a pitch success. Timing errors, release evidence and short holds are separate historical inputs.

256 synthetic learners for training (seed 1), 64 separate synthetic learners for evaluation (seed 2), model seed 42. On 3,180 next occurrences, smoothed hit rate scored 64.34% accuracy and .2239 Brier, logistic regression on four running means 65.97% and .2153, LSTM 65.66% and .2129. Lower Brier means less mean squared probability error. The simulator uses fixed skill probabilities and correlates timing and holds with skill. This tests the pipeline, gives no evidence about real learning gains and does not establish a winner. Before product use, repeat with consented learner histories split by learner and time, check calibration and compare against both baselines. Grades and drill choices remain deterministic.

### Rach3 · held-out pianist test of the pitch LSTM

Local noncommercial research only. Morsi et al., *Enabling Empirical Analysis of Piano Performance Rehearsal with the Rach3 MIDI Dataset*, ISMIR 2025. [Pinned source](https://github.com/Rach3Project/rach3_midi_dataset/tree/ecc7a2658351517a24a426b1bd2a63f45fb4a5d7) under [CC BY-NC-SA 4.0](https://github.com/Rach3Project/rach3_midi_dataset/blob/ecc7a2658351517a24a426b1bd2a63f45fb4a5d7/LICENSE). No recordings, derived training examples or weights added to the product.

Reproduce from backend with mido 1.3.3, PyTorch 2.15.0 and scikit-learn 1.10.0. The run cached the same decoded attacks in temporary storage before matching. The command below streams them directly.

```sh
work=$(mktemp -d)
rev=ecc7a2658351517a24a426b1bd2a63f45fb4a5d7
curl -fLsS "https://codeload.github.com/Rach3Project/rach3_midi_dataset/zip/$rev" -o "$work/rach3.zip"
unzip -q "$work/rach3.zip" -d "$work"
DATABASE_URL=sqlite:// OMP_NUM_THREADS=1 venv/bin/python -m app.tests.benchmarks.rach3 "$work/rach3_midi_dataset-$rev"
DATABASE_URL=sqlite:// venv/bin/python -m pytest -q app/tests/unit/test_rach3.py app/tests/unit/test_knowledge_tracing.py
```

- Archive SHA-256 `6821f740d7515b8e19384d633a01de0a9b2b1a4e7389ff668070ddd2a1747773`. Counted 3,162 rehearsal MIDIs plus eight recital files, despite the README's 3,152 figure. Excluded recitals and 155 rehearsals without corresponding MusicXML. All 3,007 eligible files had distinct hashes. P3 is the only beginner.
- Proxy label = expected pitch present in an observed attack. Group note-ons within 40 ms of the first. In disjoint groups of seven attacks, use the three on each side as exact chord context. Skip gaps over 1.5 s, conflicting score targets and unison ambiguities. No required match at the center. In P3's 2024-09-09 first Hanon file at 391.2875 s, the context suggested MIDI 65 and 77, the player struck 67 and 77. Count 65 absent and 77 present. This cannot distinguish substitutions from intentional variations. Nearby mistakes, restarts, rolled chords and entire skipped attacks can escape detection. This retrospective selection uses future context to label examples, so this is not a live error detector.
- Group by pianist, piece, written staff (hand proxy) and pitch, in date/session order. Reset state after 20 selected occurrences. Both models predict the following pitch result from earlier results alone. Unknown timing and release features stay zero. The existing 16-unit LSTM and logistic regression on running means train from scratch on three players, test on the fourth, four rotations, seed 42. Test history supplies earlier outcomes, never parameter updates. Threshold 0.5. Lower Brier is better. Higher error average precision (AP) and AUROC indicate better ranking. Pooled metrics weight repeated events, not individual pianists equally.

2,839 rehearsals contributed 574,664 pitch labels. The first label of each sequence is input only, leaving 543,059 predictions, including 10,528 absent pitches. Direct re-decoding of one file per player agreed with cached attacks. Six tests passed with seven deprecation warnings.

| Held-out player | Files contributing / eligible | Targets | Absent | Accuracy % LR / LSTM | Brier LR / LSTM | Error AUROC LR / LSTM | Error AP LR / LSTM |
|---|---:|---:|---:|---:|---:|---:|---:|
| P1 | 1831 / 1928 | 352338 | 7724 | 97.814 / 97.808 | .020327 / .021796 | .7038 / .5902 | .1341 / .0306 |
| P2 | 674 / 713 | 52060 | 1619 | 96.775 / 96.890 | .029393 / .030580 | .6952 / .5923 | .1252 / .0427 |
| P3 | 101 / 103 | 23305 | 77 | 99.652 / 99.670 | .003553 / .004118 | .5377 / .4643 | .0041 / .0033 |
| P4 | 233 / 263 | 115356 | 1108 | 99.061 / 99.039 | .008965 / .010311 | .6860 / .5993 | .1212 / .0164 |
| Pooled | 2839 / 3007 | 543059 | 10528 | 98.058 / 98.061 | .018063 / .019440 | .6742 / .4998 | .1276 / .0223 |

LR = logistic regression. Its lower Brier score and higher error AP and AUROC held for every pianist. The pooled AUROC also compares probabilities across separately fitted folds. Treat individual pianist results as the primary evidence. The only beginner had just 77 absent pitches among the evaluated targets. Predictions for this player ranked close to chance. The selected passages, unlike a complete practice attempt, strongly favor correct notes. These percentages cannot measure piano proficiency or grading accuracy.

A second run reproduced the metrics. At 0.5 the LSTM always predicted present, exactly matching the 98.061% majority baseline. LR flagged 725 of 10,528 absences (6.89% recall) with 742 false alarms (49.42% precision). P1–P4 true / false positives were 546 / 524, 78 / 138, 0 / 4 and 101 / 76. Neither model caught any P3 absences. Keep both offline. For the next experiment use independently labeled beginner attempts, including restarts, and select an alert threshold on separate validation learners.

### Rach3 loss comparison · local research only

Reran the same four held-out players, score-derived targets and logistic control using the command above. Reset the same 16-unit LSTM to seed 42 for each objective, train with full-batch Adam at 0.02 for 60 steps. Exclude padding before loss calculation. The output estimates pitch presence and zero is the rare absent class.

- Standard BCE averages over all valid targets. Weighted BCE averages the loss separately for each class in the three training players and weights the two means equally. This changes the effective class balance, so a raw score of 0.5 has a different meaning.
- Focal loss uses gamma 2, multiplying each BCE by the square of one minus the assigned probability of the observed outcome. No additional class weighting. No hyperparameter or threshold selection on test players.
- Below, an alert means predicted pitch presence below 0.5. Caught, precision, recall, F1, AUROC and AP refer to absent pitches. A dash means no alerts, so precision is undefined. Brier uses raw outputs without recalibration. AUROC and AP compare rankings independently of the 0.5 threshold. Four already studied pianists make this an exploratory comparison.

| Held out | Model | Caught | False alarms | Precision | Recall | F1 | Accuracy | Brier | Error AUROC | Error AP |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| p1 | LSTM bce | 0 | 0 | — | 0.00% | 0.00% | 97.808% | 0.021796 | 0.5874 | 0.0305 |
| p1 | LSTM weighted | 3889 | 41901 | 8.49% | 50.35% | 14.53% | 87.019% | 0.203873 | 0.7189 | 0.1560 |
| p1 | LSTM focal | 0 | 0 | — | 0.00% | 0.00% | 97.808% | 0.045216 | 0.6000 | 0.0388 |
| p1 | Logistic | 546 | 524 | 51.03% | 7.07% | 12.42% | 97.814% | 0.020327 | 0.7038 | 0.1341 |
| p2 | LSTM bce | 0 | 0 | — | 0.00% | 0.00% | 96.890% | 0.030580 | 0.5923 | 0.0427 |
| p2 | LSTM weighted | 848 | 8574 | 9.00% | 52.38% | 15.36% | 82.050% | 0.200669 | 0.7286 | 0.1546 |
| p2 | LSTM focal | 0 | 0 | — | 0.00% | 0.00% | 96.890% | 0.055903 | 0.6021 | 0.0504 |
| p2 | Logistic | 78 | 138 | 36.11% | 4.82% | 8.50% | 96.775% | 0.029393 | 0.6952 | 0.1252 |
| p3 | LSTM bce | 0 | 0 | — | 0.00% | 0.00% | 99.670% | 0.004118 | 0.4643 | 0.0033 |
| p3 | LSTM weighted | 8 | 651 | 1.21% | 10.39% | 2.17% | 96.911% | 0.136202 | 0.5057 | 0.0044 |
| p3 | LSTM focal | 0 | 0 | — | 0.00% | 0.00% | 99.670% | 0.040708 | 0.4724 | 0.0033 |
| p3 | Logistic | 0 | 4 | 0.00% | 0.00% | 0.00% | 99.652% | 0.003553 | 0.5377 | 0.0041 |
| p4 | LSTM bce | 0 | 0 | — | 0.00% | 0.00% | 99.039% | 0.010311 | 0.5993 | 0.0164 |
| p4 | LSTM weighted | 461 | 6384 | 6.73% | 41.61% | 11.59% | 93.905% | 0.149626 | 0.6974 | 0.1640 |
| p4 | LSTM focal | 0 | 0 | — | 0.00% | 0.00% | 99.039% | 0.046330 | 0.6113 | 0.0207 |
| p4 | Logistic | 101 | 76 | 57.06% | 9.12% | 15.72% | 99.061% | 0.008965 | 0.6860 | 0.1212 |
| Pooled | LSTM bce | 0 | 0 | — | 0.00% | 0.00% | 98.061% | 0.019440 | 0.4984 | 0.0222 |
| Pooled | LSTM weighted | 5206 | 57510 | 8.30% | 49.45% | 14.22% | 88.430% | 0.189139 | 0.7290 | 0.1535 |
| Pooled | LSTM focal | 0 | 0 | — | 0.00% | 0.00% | 98.061% | 0.046284 | 0.5259 | 0.0248 |
| Pooled | Logistic | 725 | 742 | 49.42% | 6.89% | 12.09% | 98.058% | 0.018063 | 0.6742 | 0.1276 |

Logistic results matched the previous comparison. The standard BCE rerun preserved alert counts but showed a small ranking difference (pooled AUROC .4984 vs .4998 previously). Weighted BCE had the best AP for each pianist and the best AUROC for the three advanced players. Its 57,510 false alarms make the raw cutoff unsuitable for coaching. For the beginner only 8 of 659 weighted alerts matched an inferred error. Focal loss with gamma 2 made no alerts. No change to grading, drills or production models. Before considering alerts, compare at a fixed alert budget on independent beginner histories with teacher labels.

Ten focused tests passed with seven existing warnings. The synthetic benchmark also retained its previous rounded accuracy and Brier results.

### Private arrangement · chord practice after reload

Passed with disposable SQLite, FastAPI 8227 and Chrome on the built frontend at 5227. Signed-in student → Upload original Copper Rain WAV → Studio → Edit phrase → correct octave and duration, delete and add a note → Optional left-hand arrangement → Roots + fifths → Suggest left hand → [review and save private copy](docs/library-verification/editor/chord-ready.png). Reload Studio before each run, select the hand stage → Notes sound right → Practice → Play now at 123 BPM.

- [Laptop labels](docs/library-verification/editor/chord-left-keys.png) agreed with delivered keyboard pairs H and semicolon (A2/E3), J and right bracket (B2/F♯3), G and L (G2/D3), then H and semicolon again. [Left hand](docs/library-verification/editor/chord-left-score.png) scored 8/8, 100%.
- [Both hands](docs/library-verification/editor/chord-both-keys.png) spanned G2–C5. Confirmed the range warning and used simulated simultaneous touch start/end on the displayed keys. [Clean run](docs/library-verification/editor/chord-both-score.png) scored 16/16, 100%.
- [Omit B2 only](docs/library-verification/editor/chord-omit-score.png) in the second chord. Server returned one miss at zero-based index 4, 15/16, 93.75% (93.8% displayed), timing 100%. C5 before it, F♯3 and B4 in that chord and the repeated B4 after it all matched. Coach named phrase 1, left hand, B2.
- Checked the three UI score requests and responses plus stored rows after reload. 40 reference outcomes, 39 correct and one missed, all event IDs, hands and pitches agreed. All 39 delivered attacks were within 40 ms of reference and their hold durations within 10 ms. The private copy retained source transcription, original IDs and eight suggested left notes. Original remained unchanged with Practice disabled and zero sessions. A second account received 404 for both Studio curricula. Only isolated test processes stopped.
- Physical key rollover, multitouch hardware and USB MIDI remain untested. On real equipment, play the same simultaneous pairs and release them independently, then test the full span by touch or MIDI. Confirm one press and release per pitch, no stuck notes or shifted pitches.

### Rach3 · nested probability calibration and alert thresholds

Run from backend with the same Rach3 checkout and versions as above (scikit-learn 1.10.0).

```sh
DATABASE_URL=sqlite:// OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 venv/bin/python -m app.tests.benchmarks.rach3_calibration "$work/rach3_midi_dataset-$rev"
DATABASE_URL=sqlite:// OMP_NUM_THREADS=1 venv/bin/python -m pytest -q app/tests/unit/test_{rach3,knowledge_tracing,song_notes,practice_alignment}.py
```

Four outer splits. For each excluded pianist, fit Platt scaling on error logits for the three remaining players, each predicted by models trained on the other two. Select thresholds on these same inner predictions only. Refit the prediction models on the three available players, then evaluate on the excluded pianist. Reused decoded attacks and temporarily cached predictions from six pairs and four triples. Both raw controls reproduced earlier alert counts exactly. Tests passed 28/28 with seven warnings.

An alert fires at or above the error-risk threshold. Raw and calibrated use 0.5. Best-F1 maximizes validation F1. Low-FP maximizes validation F1 subject to an exploratory limit of two false alarms per thousand correct pitches, keeping tied predictions together. No claim this is a suitable product limit. Held-out false positive rates exceeded the validation target (2.90 and 2.51 per thousand for LSTM and logistic respectively). Thresholds vary by fold.

| Held out | Weighted LSTM best-F1 / low-FP | Logistic best-F1 / low-FP | Low-FP LSTM caught / false | Low-FP logistic caught / false |
|---|---|---|---:|---:|
| P1 | .039342 / .317344 | .043448 / .111142 | 813 / 899 | 847 / 1009 |
| P2 | .095683 / .349358 | .054093 / .210591 | 93 / 103 | 149 / 216 |
| P3 beginner | .118026 / .320756 | .051369 / .345843 | 0 / 0 | 0 / 4 |
| P4 | .053052 / .360262 | .047434 / .366018 | 210 / 540 | 113 / 106 |

Pooled over 543,059 predictions (10,528 inferred absences). First two numbers after the policy are true and false alerts.

```text
weighted raw 5206 57510 precision 8.301% recall 49.449% F1 14.215% Brier 0.189139 mean risk 41.817%
weighted calibrated 673 565 precision 54.362% recall 6.392% F1 11.440% Brier 0.017856 mean risk 1.729%
weighted best-F1 4009 38121 precision 9.516% recall 38.079% F1 15.227% Brier 0.017856 mean risk 1.729%
weighted low-FP 1116 1542 precision 41.986% recall 10.600% F1 16.927% Brier 0.017856 mean risk 1.729%
logistic raw 725 742 precision 49.421% recall 6.886% F1 12.088% Brier 0.018063 mean risk 1.736%
logistic calibrated 548 641 precision 46.089% recall 5.205% F1 9.354% Brier 0.018040 mean risk 1.652%
logistic best-F1 2094 6751 precision 23.674% recall 19.890% F1 21.618% Brier 0.018040 mean risk 1.652%
logistic low-FP 1109 1335 precision 45.376% recall 10.534% F1 17.098% Brier 0.018040 mean risk 1.652%
```

The weighted model's calibrated Brier score improved and its mean risk moved closer to the observed 1.94%. With the low-FP policy it caught seven more absences than logistic regression at the cost of 207 additional false alarms. Neither detected any of the beginner's 77 absences under that policy. Keep both offline pending independent beginner evaluation on teacher-labeled attempts. These four players were studied in prior experiments.

### Rach3 · tempo, intervals, rhythm and prior errors

Local noncommercial experiment using the pinned Rach3 archive and software above. From backend run `DATABASE_URL=sqlite:// OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 venv/bin/python -m app.tests.benchmarks.rach3_features "$work/rach3_midi_dataset-$rev"`. The experiment reused locally decoded attacks. The pitch-history control uses `app.tests.benchmarks.rach3_calibration` and its previous saved logits. Both models received the same nine inputs per new step.

- Recent speed uses the preceding two inter-attack gaps. Estimate quarter-note BPM from the corresponding MusicXML beats divided by their combined performed duration. Include log attack rate so ambiguous passages still have a speed measurement.
- Rhythm complexity is the log base 2 ratio of longest to shortest written gap over the preceding three score attacks and the expected target. This is a local variability proxy. When identical pitch contexts have inconsistent written gaps, mark BPM and complexity unavailable with a separate flag. Written rhythm was available for 536,611 of 543,059 predictions.
- Signed interval and absolute interval use the closest pitch in the preceding attack relative to the expected note, in octaves. Previous mistakes use the last result, last five error rate and cumulative error rate in the same pianist, piece, staff and pitch block. Reset after 20 occurrences.
- The target's actual pitch, time and hold are excluded from input. Score position and expected pitch are assumed known. Retrospective matching still uses surrounding attacks to select examples. No claim of online score following. Same error proxies, weighted BCE, logistic regression, seed, four outer held-out pianists, inner calibration and validation alert budget as above. History and music features were added together, so this does not isolate individual feature contributions.

Verified all 574,664 labels and their sequence order against the original extraction. All 16 inner and outer prediction arrays matched the original target vectors. Results below use the same two-per-thousand validation false positive budget. Counts are caught / false alerts. AUROC measures ranking across thresholds.

| Player | Weighted LSTM AUROC old → new | Logistic AUROC old → new | New LSTM alerts | New logistic alerts |
|---|---|---|---|---|
| P1 | .71886 → .72751 | .70376 → .70025 | 603 / 580 | 815 / 737 |
| P2 | .72862 → .73874 | .69518 → .72298 | 64 / 45 | 151 / 244 |
| P3 beginner | .50574 → .56877 | .53769 → .48708 | 0 / 0 | 0 / 4 |
| P4 | .69743 → .73281 | .68600 → .72563 | 150 / 112 | 141 / 95 |

Pooled results for the enriched models. Counts are caught then false alarms.

```text
weighted raw 7107 192660 precision 3.558% recall 67.506% F1 6.759% Brier 0.232660 mean risk 45.891%
weighted calibrated 74 15 precision 83.146% recall 0.703% F1 1.394% Brier 0.017702 mean risk 1.711%
weighted best-F1 2108 5086 precision 29.302% recall 20.023% F1 23.790% Brier 0.017702 mean risk 1.711%
weighted low-FP 817 737 precision 52.574% recall 7.760% F1 13.524% Brier 0.017702 mean risk 1.711%
logistic raw 855 755 precision 53.106% recall 8.121% F1 14.088% Brier 0.017738 mean risk 1.794%
logistic calibrated 185 200 precision 48.052% recall 1.757% F1 3.390% Brier 0.018123 mean risk 1.504%
logistic best-F1 1811 3761 precision 32.502% recall 17.202% F1 22.497% Brier 0.018123 mean risk 1.504%
logistic low-FP 1107 1080 precision 50.617% recall 10.515% F1 17.413% Brier 0.018123 mean risk 1.504%
```

P3 had 76 inferred absences in 22,883 Hanon targets and one in 422 Mozart targets. The enriched LSTM averaged 0.88% risk on Hanon and 1.33% on Mozart. Logistic averaged 1.53% and 1.30%. Both overestimated the observed rates. Beginner average precision was .00576 for the LSTM and .00415 for logistic, with prevalence .00330. Even the unrestricted validation F1 cutoffs caught none of the beginner's absences, with 28 and 34 false alarms respectively. Keep offline. Additional independently labeled beginner histories are needed before drawing conclusions for learners.

15 tests passed with seven existing warnings. The previous synthetic benchmark reproduced its rounded metrics. Added checks for time and interval units, inconsistent score rhythms, and excluding the target answer and other pieces from mistake history.

### Independent beginner piano datasets · local research

Downloaded to temporary storage only. No models, source recordings, participant IDs or row-level data included in the product. Three studies have different observation units. Do not pool their labels or compare performance percentages directly to Rach3.

- Caramiaux et al. (2018), [study and reference exercise, Fig. 1](https://journals.plos.org/plosone/article?id=10.1371/journal.pone.0193580), [Zenodo data](https://zenodo.org/records/1144953), CC BY-ND 4.0. Used HTTP ranges to retrieve only selected MIDI-note control WAVs from Dataset_Timing_Motor_Skill_Learning.zip. For each participant 1–48 extract phase 02 trials 001–008 ending in `_midi-notes.wav` to `p{participant}-{trial}.wav` (unpadded integers). Decode changes of nonzero control level at 48 kHz, round level × 120 to MIDI. Sequence 1 uses 48, 55, 52, 59, 62, 65, 71, 77. The waveform cannot reveal immediate repeats with no level change. No inference from audio timbre or motion files.
- Chmiel et al. (2025), [study](https://journals.plos.org/plosone/article?id=10.1371/journal.pone.0320055), [public OSF study data](https://osf.io/2gvty/). No explicit dataset license found in the project metadata. Local evaluation only. Use replicreslong_di.csv. Match test items 2 and 3 by participant, block, tune and device. Predict whether length-adjusted pitch similarity (score type 7) stays flat or falls after practice, using only first-try measures, device, block and earlier sequence inputs. 207 complete pairs from 61 learners, including 103 keyboard and 104 virtual piano pairs. Eight unmatched groups excluded.
- Lappe et al. (2018), [novice pitch-feedback study](https://zenodo.org/records/1477210), CC BY 4.0. Downloaded and checked all five CSVs. Each summarizes 29 participants across three conditions. No trial ordering, so excluded from next-attempt training.

Verified all 384 selected WAV members against ZIP CRC32, OSF files against SHA-256 and Zenodo condition CSVs against MD5. Only the selected entries were fetched from the large archive. From backend with the temporary study files in $data run:

```sh
PYTHONPATH=. DATABASE_URL=sqlite:// OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 venv/bin/python -m app.tests.benchmarks.beginner_piano "$data"
DATABASE_URL=sqlite:// OMP_NUM_THREADS=1 venv/bin/python -m pytest -q app/tests/unit/test_{beginner_piano,knowledge_tracing,rach3,practice_alignment}.py
```

Each model was trained separately per task. Six GroupKFold splits hold out entire learners. Fit feature scaling on training observations, average LSTM seeds 42–44 and use the existing logistic baseline. Previous trial features include exact sequence, aligned hit fraction, length difference, median inter-onset time and variability. Pitch prediction also uses recent and cumulative success for that pitch, interval and position. The seven next trials per person yield 336 phrases and 2,688 expected notes. Extra presses count against exact sequence, while the existing alignment can still match every target. Retry improvement is a separate task with short sequences across teaching blocks. No calibration or threshold search. Counts after the task are learners, predictions and adverse outcomes. TP and FP use raw risk above 0.5. Prevalence is the training fold rate, which varies across splits and is a Brier reference only.

```text
Retry without improvement 61 207 57
Prevalence AUC 0.4179 AP 0.2375 Brier 0.20126 TP 0 FP 0
Logistic AUC 0.6545 AP 0.4081 Brier 0.19052 TP 9 FP 12
LSTM AUC 0.6240 AP 0.3801 Brier 0.23362 TP 21 FP 25
Weighted AUC 0.5895 AP 0.3787 Brier 0.26727 TP 23 FP 39
Imperfect phrase 48 336 85
Prevalence AUC 0.3753 AP 0.2067 Brier 0.19213 TP 0 FP 0
Logistic AUC 0.6769 AP 0.4566 Brier 0.17096 TP 16 FP 10
LSTM AUC 0.6684 AP 0.5396 Brier 0.16317 TP 29 FP 13
Weighted AUC 0.6497 AP 0.5019 Brier 0.20827 TP 39 FP 50
Pitch miss 48 2688 16
Prevalence AUC 0.2066 AP 0.0046 Brier 0.00594 TP 0 FP 0
Logistic AUC 0.3052 AP 0.0050 Brier 0.00652 TP 0 FP 2
LSTM AUC 0.6497 AP 0.0170 Brier 0.00624 TP 0 FP 0
Weighted AUC 0.7048 AP 0.0130 Brier 0.02814 TP 0 FP 93
```

The standard LSTM gave the lowest phrase Brier score and highest average precision. Logistic regression led on retry Brier and average precision. No model caught any individual missing or substituted pitch at this threshold. Only 16 positive note targets and one fixed exercise limit interpretation. These learner splits are internal validation, not independent product validation. Keep the models offline. 28 tests passed with seven warnings.

### Unseen student and unseen phrase together

Local evaluation. Used two new exercise sets from the same [Caramiaux archive](https://zenodo.org/records/1144953), not a new cohort. [Figure 1](https://journals.plos.org/plosone/article?id=10.1371/journal.pone.0193580) shows the three orders. Downloaded 384 additional MIDI-note control tracks by range request. Checked every member against the archive CRC. Use the prior phase 02 files plus phases 06 and 07 for players 1–48 and trials 1–4 in each, naming the new tracks p{player}-{phase}-{trial}.wav with unpadded integers. Also re-evaluated the 18-tune [Chmiel study](https://osf.io/2gvty/) above. The [six-exercise Hanon archive](https://zenodo.org/records/3898631) index did not establish beginner identity or ordered attempts, so it was not used.

From backend with the same study directory and dependencies:

```sh
DATABASE_URL=sqlite:// OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 venv/bin/python -m app.tests.benchmarks.unseen_phrases "$data"
DATABASE_URL=sqlite:// OMP_NUM_THREADS=1 venv/bin/python -m pytest -q app/tests/unit/test_{beginner_piano,knowledge_tracing,rach3,practice_alignment}.py
```

Crossed six student groups with three exercise groups, retraining for every combination. Excluded all evaluation students and every held-out exercise from fitting, including scaling. Each test target was scored exactly once. The three related eight-note exercises use the same pitches in different orders. Predict whether the following attempt deviates from the ordered pitches, given one to three earlier attempts on the exercise. This cannot predict the first encounter. Each held-out phase has 144 predictions. In the separate retry experiment the held-out groups are defined by tune name. Earlier inputs from the test learner are available at inference and retry answers are never inputs. Target is no improvement in length-adjusted pitch similarity. The two tasks have separate models.

Raw error risk above 0.5, no threshold tuning. Same features, 16-unit LSTM, seeds 42–44 and logistic control as above. Weighted denotes weighted BCE. AP is error average precision, TP true alerts and FP false alarms. Pooled metrics are descriptive given the small number of exercises.

```text
Retry 61 207 57
Prevalence AUC 0.5025 AP 0.2700 Brier 0.20030 TP 0 FP 0
Logistic AUC 0.6435 AP 0.4261 Brier 0.19720 TP 14 FP 20
LSTM AUC 0.5724 AP 0.3489 Brier 0.27064 TP 17 FP 32
Weighted AUC 0.5650 AP 0.3341 Brier 0.30183 TP 24 FP 47
Phrase 48 432 108
Prevalence AUC 0.3810 AP 0.2010 Brier 0.19111 TP 0 FP 0
Logistic AUC 0.7084 AP 0.5262 Brier 0.15729 TP 25 FP 11
LSTM AUC 0.7101 AP 0.5389 Brier 0.15703 TP 36 FP 18
Weighted AUC 0.7228 AP 0.5440 Brier 0.19353 TP 60 FP 66
Phase 2 48 144 39
Prevalence AUC 0.4179 AP 0.2421 Brier 0.20119 TP 0 FP 0
Logistic AUC 0.6989 AP 0.5256 Brier 0.17141 TP 10 FP 5
LSTM AUC 0.7526 AP 0.5617 Brier 0.17156 TP 16 FP 11
Weighted AUC 0.7028 AP 0.5244 Brier 0.22867 TP 25 FP 36
Phase 6 48 144 33
Prevalence AUC 0.3591 AP 0.1884 Brier 0.18103 TP 0 FP 0
Logistic AUC 0.7136 AP 0.5403 Brier 0.14506 TP 8 FP 4
LSTM AUC 0.6481 AP 0.5228 Brier 0.14799 TP 9 FP 3
Weighted AUC 0.6948 AP 0.5554 Brier 0.18098 TP 15 FP 15
Phase 7 48 144 36
Prevalence AUC 0.3704 AP 0.2097 Brier 0.19110 TP 0 FP 0
Logistic AUC 0.7276 AP 0.5807 Brier 0.15540 TP 7 FP 2
LSTM AUC 0.7191 AP 0.5871 Brier 0.15153 TP 11 FP 4
Weighted AUC 0.7623 AP 0.6071 Brier 0.17095 TP 20 FP 15
```

Phrase precision / recall / F1 were 69.44% / 23.15% / 34.72% for logistic regression, 66.67% / 33.33% / 44.44% for standard LSTM and 47.62% / 55.56% / 51.28% for weighted LSTM. The standard LSTM caught 11 additional imperfect attempts with seven additional false alarms versus logistic. Pooled Brier and AUROC differences were small and the ranking varied by exercise. Logistic had better AP and Brier on the independent retry task. 30 tests passed with seven warnings. The original beginner benchmark output reproduced exactly. No production changes or external data processing.

### Independent non-musician cohort · next-attempt phrase test

Bianco, Gold, Johnson et al. (2019), [Scientific Reports](https://www.nature.com/articles/s41598-019-53510-w), [OSF x42sz](https://osf.io/x42sz/). Local research only. Downloaded the behavioral table, README, stimulus scores and context metadata to temporary storage. No participant data or trained weights added to Melodix. Use behav_dat.txt (SHA-256 b96de25e9c4122a0d76ea3e9a731f8a5c0af48628d89f4b4b7f835a9c9cbd835) alongside the earlier Caramiaux three-exercise files. From backend:

```sh
DATABASE_URL=sqlite:// OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 venv/bin/python -m app.tests.benchmarks.independent_piano "$data"
DATABASE_URL=sqlite:// OMP_NUM_THREADS=1 venv/bin/python -m pytest -q app/tests/unit/test_{beginner_piano,knowledge_tracing,rach3,practice_alignment}.py
```

Excluded the musician, recall block and trial zero per the README. The 26 non-musicians heard nine context notes and played four cued keys per melody. Trials 1–4 give 1,664 attempts and 1,248 next-attempt targets. Target error means wrong key count (63) or a wrong key with correct count (34). Timing alone is excluded. Trial order agreed with trialnum. The four pages of the stimulus PDF show four distinct finger patterns across 16 melodies. Grouping IDs 0–3, 4–7, 8–11 and 12–15 assumes score order, consistent with the predictable/unpredictable metadata. The data table has no explicit fingering field. The independent external test does not depend on this assumption.

Train on earlier Caramiaux learners alone for external transfer, then compare Bianco-only and pooled retraining across six student splits crossed with four presumed pattern groups. Each test target appears once per comparison. Fit scaling only on training rows. Both models share prior exactness, prior count mismatch, cumulative imperfect fraction and attempt number. This excludes incompatible timing and demographics. Same LSTM seeds, losses and 0.5 risk cutoff as the earlier run. Raw weighted outputs are uncalibrated. These are retrospective predictions after at least one attempt. TP counts predicted imperfect attempts and FP counts false alerts.

```text
Caramiaux to OSF 26 1248 97
Prevalence AUC 0.5000 AP 0.0777 Brier 0.10136 TP 0 FP 0
Logistic AUC 0.6204 AP 0.1792 Brier 0.08788 TP 23 FP 55
LSTM AUC 0.6284 AP 0.1802 Brier 0.08163 TP 12 FP 13
Weighted AUC 0.6287 AP 0.2119 Brier 0.16622 TP 29 FP 123
OSF crossed 26 1248 97
Prevalence AUC 0.3648 AP 0.0584 Brier 0.07241 TP 0 FP 0
Logistic AUC 0.4767 AP 0.0807 Brier 0.07424 TP 0 FP 0
LSTM AUC 0.4821 AP 0.0811 Brier 0.07391 TP 0 FP 1
Weighted AUC 0.4039 AP 0.0962 Brier 0.21609 TP 17 FP 186
Combined crossed 26 1248 97
Prevalence AUC 0.3629 AP 0.0581 Brier 0.07585 TP 0 FP 0
Logistic AUC 0.5924 AP 0.1483 Brier 0.07262 TP 1 FP 6
LSTM AUC 0.5811 AP 0.2034 Brier 0.07097 TP 11 FP 9
Weighted AUC 0.5891 AP 0.2023 Brier 0.18388 TP 33 FP 145
```

Standard LSTM had the best pooled Brier and average precision, but caught only 11/97 with nine false alerts. Logistic detected 1/97 with six false alerts and had slightly higher pooled AUROC. Standard LSTM trained on the new study alone was near chance. The task uses mapped keys and only four-note responses. No live coaching changes. Treat the combined fit as exploratory since the same new study was used for the initial external evaluation.
