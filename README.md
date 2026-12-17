# Melodix

Melodix is a local piano-learning app with a ten-unit Section 1 course, a virtual piano, song practice, and classroom tools. The frontend uses React, TypeScript, and Vite. FastAPI, SQLAlchemy, Alembic, and SQLite provide the local backend.

## Run locally

Use Python 3.12 and a Node.js version supported by the installed Vite release. The backend requirements include audio packages.

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp ../.env.example .env   # first setup only
alembic upgrade head
python -m app.db.seed_section_one
python -m app.db.seed_course_pilot   # Unit 1 pilot rows (unpublished); safe to rerun
uvicorn main:app --reload
```

The API defaults to port 8000. Interactive docs are at `/docs` and liveness is at `/health/live`. Run migrations from `backend/` using the history in `backend/alembic`. The Section 1 seed is safe to rerun. To rebuild a disposable development database from scratch, `python scripts/reset_dev_db.py --confirm` **deletes** the configured local SQLite file and seeds the older Ear-First path. Back up any learner data first and run the Section 1 seeder afterward.

```bash
cd frontend
npm install
npm run dev -- --port 5175
```

The frontend defaults to the API on port 8000. Set `VITE_API_URL` if you start the backend on another port. Set `DATABASE_URL` and `SECRET_KEY` through environment configuration and keep credentials out of Git. Redis/Celery, MinIO, Ollama, Google sign-in, and Spotify search are optional for the demo below. The Unit 1 course pilot preview is shown only to user IDs listed in `COURSE_PILOT_STUDENT_IDS` (comma-separated, empty by default). Restart the backend after changing it.

Piano samples for the course pilot are bundled in `frontend/public/soundfonts/fluidr3/` (FluidR3_GM, [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/us/), via [gleitz/midi-js-soundfonts](https://github.com/gleitz/midi-js-soundfonts)); see the README there.

## How progress works

- **Practice time and Daily Goal.** The practice clock counts time on practice screens while the tab is visible, has activity within the last 60 seconds, and owns the most recent practice activity across tabs. It flushes roughly every ten seconds and when leaving the screen. `POST /students/me/practice-time` atomically adds seconds to one `practice_days` row per student and local date. Dashboard and Progress read whole minutes and the profile goal from `GET /students/me/stats`. Teacher views read the same seconds. The one-off song backfill merged overlapping sessions, split intervals at UTC midnight, and skipped post-cutover records and missing, zero, or longer-than-three-hour durations.
- **Shared student summary.** [student_summary()](backend/app/services/student_summary.py) supplies practice time, XP, level, completed lessons, accuracy, activity status, and streak to the learner and teacher views. A streak counts consecutive local days ending today or yesterday with an answered course question, a finished lesson run, or a saved song session. Time logged by the practice clock alone earns no streak day. The browser offset takes priority, then the last offset stored on the student profile, then UTC. Only a real completion timestamp contributes to the lesson count.
- **Accuracy and teacher signals.** Overall accuracy uses 30 days of `course_lesson_attempts`, per-note `practice_note_results`, and `course_attempts` without attached note results. A linked per-note result takes the place of the parent attempt in the accuracy denominator. Only correct answers count in the numerator. Below 20 answers, the UI says **Not enough data yet**. Average response time uses at least ten recorded course responses between 1 and 30,000 ms. The overall **Struggling** flag and the list of individual notes due for review are separate teacher signals.
- **XP and quests.** `total_xp()` adds `user_stats.xp` from the course to `practice_sessions.xp_earned` from song sessions. The lesson pass bonus is 10 XP for drills or 20 for a song, plus 5 XP per newly earned star. Stars start at 600, 800, and 950 points. Finished runs also update the applicable daily quest counters. XP sets the shared level at 0, 200, 500, 1,000, 2,000, 3,500, and 5,000 XP. Course reads `/api/v1/course/gamification` for XP, streak, and quests.
- **Skill mastery and review.** `skill_mastery()` combines the most recent 20 answers per skill across sources and computes `strength = recent accuracy × 0.5^(days idle / 30)`. Note skills use octave-qualified names and combine course lesson answers with per-note practice results. Rhythm recommendations used to group by rhythmic value. They now use the drill lesson ID for Units 3, 4, 8, and 9. Each rhythm answer measures the whole tap pattern. A skill with fewer than five answers has insufficient data. Below 0.70 strength it is Learning and due for review. With enough data, 0.90 or higher and at least ten answers is Mastered. The remaining skills are Practising. Course review, Progress mistakes, adaptive practice, and the teacher's weak-note ranking use this same rule. Adaptive practice uses unlocked lessons and picks its confidence rounds from Mastered notes.
- **Section 1 drill scoring and Continue.** The server scores the first answer for each exercise in the current run from `user_exercise_attempts`, rejects incomplete or expired runs, and saves the result in `course_lesson_runs`. A failed run is still recorded. Review and placement write only `course_lesson_attempts` and stay outside the run score. `GET /api/v1/course` supplies the path states, unit passed totals, badges, review list, and Continue link for Course and Dashboard. Three or more due skills can take priority before a review is finished that local day. Historical under-600 completions keep their unlocks and stay outside the passed totals.
- **Placement.** An empty Section 1 path offers the check alongside the default Unit 1 entry. It reuses the drills, stops at the first wrong answer, and places at most Units 1–8. Rhythm requires a tap for each sounded note within the existing inclusive ±100 ms tolerance. Each answer writes one `course_lesson_attempts` row with `step=placement`. Completing the check sets `placed_at` on both lessons in each placed unit. Placed lessons unlock progress without a completion count, score, stars, XP, quest credit, or streak day of their own. The actual answers contribute to mastery, accuracy, and streak. A retake before the first real run replaces the previous placement and retains all answers. A later real pass earns its own completion and rewards.

### Thresholds and rationale

The names and values below are from [mastery_config.py](backend/app/core/mastery_config.py). Rationale explains what each cutoff is intended to balance. The song-phase rules apply to song practice progress. They are separate from the per-skill rules used for Section 1 review.

- `MASTERY_ACCURACY_THRESHOLD = 85%` requires consistently clean song practice. `MASTERY_TEMPO_THRESHOLD = 90%` requires practice near target tempo when the song has one.
- `MASTERY_MIN_SESSIONS = 3` prevents a one-off song performance from mastering a phase. `MASTERY_ROLLING_WINDOW = 3` lets recent runs determine the current song-phase average.
- `PHASES = (1, 2, 3)` records melody → chords → two hands. The active song-progress loop currently spells out the same order.
- `XP_PER_ACCURACY_POINT = 1.5` scales song-session XP with accuracy and yields at most 150 XP at 100%.
- `STATUS_ACTIVE_MAX_DAYS = 2` permits normal rest days. `STATUS_SLOWING_MAX_DAYS = 6` gives a warning during days 3–6 before a full missed week becomes Inactive. No recorded activity gives Not started.
- `NEED_REVIEW_ACCURACY_BELOW = 70%` is the common weak baseline. `STRUGGLING_ACCURACY_BELOW` reuses it for the teacher's overall accuracy flag after the 20-answer minimum. `SKILL_REVIEW_BELOW = 0.70` applies the same numeric cutoff to decayed per-skill strength.
- `SKILL_ANSWER_WINDOW = 20` makes review respond to recent mistakes and recoveries. `MASTERY_HALF_LIFE_DAYS = 30` halves strength after a month idle so practiced skills can come due again.
- `SKILL_MIN_ANSWERS = 5` blocks recommendations from sparse evidence. `SKILL_MASTERED_MIN_ANSWERS = 10` and `SKILL_MASTERED_STRENGTH = 0.90` require both more evidence and stronger performance for Mastered.
- `PASS_SCORE = 600` aligns progress with the first star. `RUN_WINDOW_HOURS = 2` gives a learner time to finish a drill while limiting stale run answers.
- `STREAK_RESET_HOURS = 36` was an elapsed-time grace period. The current calendar-day streak does not use it. `FALLING_BEHIND_INACTIVE_DAYS = 7` is the old weekly-warning cutoff; no live reader uses it. The teacher's current Inactive boundary follows the six-day Slowing limit.

## Demo walkthrough

Use a fresh local student and a teacher who can see that student through an active classroom membership. Set the student's **Daily Goal** to one minute through Profile to make the clock easy to show. Use the on-screen piano. Prepare the accounts and classroom before presenting.

1. **Open Course as the new student.** Expect **Continue: Unit 1 drills**, the placement offer, and **Nothing to review right now**. Dashboard Up Next also points to Unit 1. Behind it: `GET /api/v1/course` reads curriculum and empty learner progress.
2. **Take placement.** Answer both C4 questions, then both D4 questions correctly. Start the Unit 3 metronome and deliberately miss its taps. Expect **You start at Unit 3**, four Placed lessons across Units 1–2, and **Not enough data yet** for the sampled skills. Behind it: `/api/v1/course/placement`, `course_lesson_attempts` (five answers), and `course_lesson_progress.placed_at` (four lessons).
3. **Fail and pass a scored drill.** Open the placed **C4: drills**. Choose D4 for locate, C3 for match, and the middle of the staff for create. Save for **0/1000** and **Placement kept**. Try again, choose C4 twice, put the quarter note on the low C ledger line, and save. Expect **1000/1000**, three stars, and **+25 XP**. Unit 1 song stays open and Unit 3 stays Current. Behind it: `user_exercise_attempts` (six answers), `course_lesson_runs` (two runs), and `course_lesson_progress` (one real completion).
4. **Review C4.** Return to Course. Under **Skills to review**, expect **C4 · Learning · 8 answers**. Select **Start review**, find C4 correctly, and deliberately name it D on the second question. Expect **Review complete**. C4 now has ten answers and about 0.60 strength. Behind it: `/api/v1/course/review`, two `course_lesson_attempts` records, and the mastery aggregation.
5. **Show the Daily Goal.** Keep a drill open with the tab in front and interact regularly until a full minute has been recorded. Avoid submitting another answer if you want the counts below to match. Return to Dashboard and show **1 / 1** and **Continue: Unit 3 drills**. Behind it: `POST /students/me/practice-time`, `practice_days`, and `GET /students/me/stats`.
6. **Switch to the teacher.** Open the student's detail page. Expect **25 XP**, **one completed lesson**, **Placed out of 3 lessons**, a **one-day streak**, **one minute today**, and Unit 3 drills as the next lesson. Overall accuracy says **Not enough data yet** because the student has 13 answers. Behind it: `GET /teacher/students/{student_id}`, `class_memberships`, and the same student summary used by the learner.

## Known issues and limitations

- **Rotate secrets before any deployment.** Commit c5d356f6 added `.claude/adaptive-src.tgz`, which contains a copy of `backend/.env` (Google OAuth client secret, `SECRET_KEY`, MinIO credentials). The tarballs are now untracked, but they stay in Git history, which is public on GitHub. Rotate those values before deploying anywhere.
- Course lesson fetch, attempt logging and completion work by slug. UUID lookups can raise `TypeError` because `backend/app/api/course.py` imports `uuid5` as `UUIDType` and calls it with a single lesson ID. Use the lesson slug for these endpoints.
- Song scores are client-computed and range-checked at 0–1000. Per-answer validation uses the note or tap timings reported by the browser.
- The older Ear-First path is still published. When Section 1 is absent, its `CourseLesson` fallback scores all of a lesson's answers and shares `find` and `name` steps between drills and review.
- `CourseLesson` destination logic is unit-tested and was browser-checked in F1, but has not been re-verified in the current real-learner flow.
- A backend outage during initial login restoration can sign the learner out. If the session is already loaded, Course shows Retry. Failed practice-clock posts drop those seconds.
- Historical activity timestamps use the student's current stored offset to derive local days. DST changes or travel can move past activity across midnight. Historical backfilled practice seconds use UTC buckets.
- The inspected backend Python 3.12 environment imports NumPy and SoundFile. librosa is declared in `backend/requirements.txt` but is absent from that environment. SciPy, mir_eval, and torch are also absent. The note-recognition project uses its own environment.
- Retired streak columns remain in the database. The backend baseline has 32 known failures or errors and `npm run test:notes` has one known failure. The latter's assertion counts each oscillator as a separate played note, even though playback emits four harmonics per note.

### Backend baseline failures

The wrap-up full run had 259 passes, one skip, 27 failures, and five setup errors. The 32 affected test IDs matched the earlier baseline. Causes below reflect what the captured run showed.

- `app/tests/unit/test_melody_processor.py::test_cleanup_prefers_coherent_melody_over_isolated_high_accompaniment`. The mocked `librosa` module lacks `load`.
- `tests/test_auth.py::test_register_success`. Registration response validation fails because `id` and `is_active` are null in the test.
- `tests/test_auth.py::test_register_duplicate_email`. Registration response validation fails because `id` and `is_active` are null in the test.
- `tests/test_auth.py::test_login_success`. The test account login returns 400, “Incorrect email or password.”
- `tests/test_auth.py::test_get_users_me`. Login returns no `access_token`, so the profile assertion is never reached.
- `tests/test_auth.py::test_unauthorized_access`. The test gets an incomplete user object and response validation fails instead of returning 401.
- `tests/test_auth.py::test_refresh_token`. Login returns no `refresh_token`.
- `tests/test_auth.py::test_google_auth_new_user`. The test patches `app.api.auth.id_token`, which no longer exists.
- `tests/test_auth.py::test_google_auth_invalid_token`. The test patches `app.api.auth.id_token`, which no longer exists.
- `tests/test_bpm_detection.py::test_bpm_detector_confidence`. MinIO is unavailable in the test and the storage service is `None` at `download_bytes`.
- `tests/test_bpm_detection.py::test_bpm_detector_valid_audio`. MinIO is unavailable in the test and the storage service is `None` at `download_bytes`.
- `tests/test_celery_integration.py::test_celery_health_endpoint`. The requested Celery health route returns 404.
- `tests/test_celery_integration.py::test_maintenance_health_check_task`. The run cannot connect to the Redis broker at 127.0.0.1:6379.
- `tests/test_dashboard_flows.py::test_seeded_dev12345_classroom_is_visible_end_to_end`. The class join request returns 429 from the join rate limit.
- `tests/test_lessons.py::test_unauthorized_access`. Unauthenticated `GET /lessons` returns 200 where the test expects 401.
- `tests/test_lessons.py::test_create_lesson_as_student_rejected`. The lesson test stops in its login helper because the response lacks `access_token`.
- `tests/test_lessons.py::test_create_lesson_as_teacher`. The lesson test stops in its login helper because the response lacks `access_token`.
- `tests/test_lessons.py::test_list_lessons_student_sees_published_only`. The lesson test stops in its login helper because the response lacks `access_token`.
- `tests/test_lessons.py::test_list_lessons_teacher_sees_own`. The lesson test stops in its login helper because the response lacks `access_token`.
- `tests/test_lessons.py::test_get_lesson_detail`. The lesson test stops in its login helper because the response lacks `access_token`.
- `tests/test_lessons.py::test_update_lesson_non_owner_rejected`. The lesson test stops in its login helper because the response lacks `access_token`.
- `tests/test_lessons.py::test_update_lesson_owner`. The lesson test stops in its login helper because the response lacks `access_token`.
- `tests/test_lessons.py::test_delete_lesson`. The lesson test stops in its login helper because the response lacks `access_token`.
- `tests/test_lessons.py::test_filtering_and_searching`. The lesson test stops in its login helper because the response lacks `access_token`.
- `tests/test_lessons.py::test_lesson_progress`. The lesson test stops in its login helper because the response lacks `access_token`.
- `tests/test_profile.py::test_profile_unauthorized`. The requested profile route returns 404 where the test expects 401.
- `tests/test_spotify_endpoints.py::TestSpotifyEndpoints::test_search_songs_spotify`. Search returned no results instead of one. External providers reported DNS failures during the run.
- `tests/test_profile.py::test_get_profile`. Setup errors because registration returns null `id` and `is_active`.
- `tests/test_profile.py::test_update_profile`. Setup errors because registration returns null `id` and `is_active`.
- `tests/test_profile.py::test_update_profile_partial`. Setup errors because registration returns null `id` and `is_active`.
- `tests/test_profile.py::test_update_user_info`. Setup errors because registration returns null `id` and `is_active`.
- `tests/test_profile.py::test_complete_onboarding`. Setup errors because registration returns null `id` and `is_active`.

Frontend baseline test: `frontend/tests/pianoNotes.test.ts` → **on-screen and laptop white keys share canonical name, MIDI, and frequency**. The second captured oscillator is C4's second harmonic (~523.25 Hz), while the assertion expects the next note D4 (~293.66 Hz).

### Leftovers to review later

- `user_stats.streak_days`, `user_stats.last_practice_date`, and `student_learning_states.practice_streak_days` are obsolete storage. Audit external readers and then remove the columns in a data migration. The compatibility response named `practice_streak_days` already computes the live streak.
- `user_stats.hearts_updated_at` remains from the retired hearts counter. Check old exports or clients before dropping it. `STREAK_RESET_HOURS` and its unused import can be removed with that compatibility cleanup. Remove `FALLING_BEHIND_INACTIVE_DAYS` after confirming external config imports, and either use `PHASES` for the song loop or remove the duplicate constant.
- `student_learning_states.total_xp` is separate legacy storage exposed by the curriculum state response. Move that response onto the shared XP total or retire it after identifying any clients. Other fields in that table still support song resume and should be preserved.
- `GET /api/v1/course/recommended-review` has no current frontend caller since the full path response started carrying the review list. Deprecate the separate endpoint after checking external consumers. The old curriculum path and checkpoint endpoints also have no current frontend caller. Check for scripts and clients before retiring them.
- The older Leitner scheduler still uses `course_learner_items` (box and due date) and `course_confusion_pairs` through `/api/v1/course/mistakes` and `/api/v1/course/targeted-practice`. Item mastery below 0.80, recorded errors, and confusion pairs drive that legacy workflow. Keep it while the fallback and legacy targeted-practice screens are supported. Plan a data export or migration before retiring it. `course_attempts` still feeds summary accuracy and activity and should be preserved.
- The published Ear-First path remains a compatibility fallback. Check who uses it before unpublishing it or removing the old CourseLesson flow.

## Checks

Run `python -m pytest -q` from `backend/` and compare failures with the baseline above. The MinIO storage test can skip when storage is unavailable. From `frontend/`, run `npm run build`, `npm run test:learning`, `npm run test:activity`, and `npm run test:time`. Run `npm run test:notes` separately to confirm its known failure.
