# Melodix local release checks · 18 December 2026

**Release held.** Tested with disposable email accounts through the existing signed-in app, Vite on 5185 and FastAPI on 8184. Browser checks below are observations from local Chromium automation. The browser driver was temporary. The commands below run the repository tests, followed by manual steps to repeat the browser checks. No shared database upgrade, push or deployment.

## Signed-in acceptance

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
python -c 'import main; print(main.app.title)'
python -m pytest -q tests/test_classroom_permissions.py tests/test_teacher_views.py tests/test_teacher_api.py tests/test_audio_import.py
python -m pytest -q app/tests/unit/{test_importers,test_validation_chords,test_learnable,test_placement,test_practice_session_persistence,test_practice_alignment,test_assignment_audio,test_section_one_seed,test_seeded_song_library,test_curriculum_5_steps,test_song_learning_stages,test_practice_session_service,test_student_summary,test_skill_mastery,test_course_coach}.py
cd ../frontend
npm ci --no-audit --no-fund
node_modules/.bin/tsc -b --pretty false
for t in scoring learning songrun notes activity result time; do npm run test:$t; done
npm run build
```

Use Bash or zsh for brace expansion. Fresh Python 3.11 install, pip check, migration, import and 18 integration tests passed. The 106 unit tests ran in the existing environment. All seven frontend scripts, typecheck and build passed. Clean npm install and build also passed before final edits. Build warnings include chunk size and mixed dynamic/static imports. A clean Python 3.12 resolution selected an old resampy using removed imp. Use 3.11 for this check.

## Remaining gates

- [ ] Record a licensed or original real piano take with human-checked MIDI. Compare raw, arranged and taught notes per hand, tempo, missed/extra pitches and onset errors. Repeat with Kong once a local checkpoint is available. No real take or Kong result here. Verify editing and reimport after correction, variable tempo and unlabeled hands. Current fixture has explicit hand tracks and one tempo.
- [ ] Connect a physical MIDI keyboard, hold C E G, release in reverse, disconnect and reconnect. On an acoustic piano check C4 D4 with room noise, permission denial and melody-only messaging. Check timing latency under load. No physical input verified.
- [ ] Repeat submission, playback and unauthorized reads on actual MinIO. Test a clean full stack including Redis and Celery, upgrade a disposable copy of existing progress, and check rollback. Google sign-in was not verified (button request returned 403).
- [ ] Verify direct Jingle suggestion after Unit 7, broader course progression, roster enrollment entirely through UI, all search providers and independent audio tuning. Review whether client-reported completion scores need server attestation before consequential grading.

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
