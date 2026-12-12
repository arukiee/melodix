# Melodix

Melodix is a local piano learning app with an Ear-First course, virtual-piano practice, progress tracking, and classroom tools. The backend uses FastAPI, SQLAlchemy, Alembic, and SQLite by default; the frontend uses React, TypeScript, and Vite.

## Local setup

Use Python 3.12 and Node.js 20 or newer. The backend dependency list includes audio and transcription packages, which may take time and disk space to install.

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp ../.env.example .env
alembic upgrade head
uvicorn main:app --reload
```

The API runs at `http://localhost:8000`; interactive API docs are at `/docs`. The liveness check is `/health/live`.

In another terminal:

```bash
cd frontend
npm install
npm run dev
```

Vite prints the local app URL. By default the frontend connects to the API on port 8000. Set `VITE_API_URL` in `frontend/.env.local` only when the API runs elsewhere.

## Environment

For the default local setup, copy `.env.example` to `backend/.env`. `DATABASE_URL` and `SECRET_KEY` are the core settings. Keep `SECRET_KEY` private and replace the example value for any shared environment.

SQLite is the default database. Redis, MinIO, and Ollama are optional for the basic course and local practice flow; configure `REDIS_URL`, `MINIO_ENDPOINT`, `MINIO_ROOT_USER`, `MINIO_ROOT_PASSWORD`, `MINIO_SECURE`, `MINIO_BUCKET`, and `OLLAMA_HOST` when using those services. Google sign-in and Spotify search use the optional `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GOOGLE_REDIRECT_URI`, `SPOTIFY_CLIENT_ID`, and `SPOTIFY_CLIENT_SECRET` settings. Celery uses `CELERY_BROKER_URL` and `CELERY_RESULT_BACKEND`.

Never commit real credentials or private keys.

## Reset and seed the course

This removes the configured local SQLite database, applies the migrations, and seeds Ear-First Piano Foundations Units 1 and 2:

```bash
cd backend
source .venv/bin/activate
python scripts/reset_dev_db.py --confirm
```

The reset script refuses non-development environments, non-SQLite databases, and database files outside `backend/`.

## Section 1 prototype

The Section 1 prototype reuses the existing React/FastAPI app and its SQLAlchemy curriculum. Apply the new migration, then seed the 10-unit course and its 10 song lessons:

```bash
cd backend
source .venv/bin/activate
alembic upgrade head
python3 -m app.db.seed_section_one
```

Start the frontend with `cd frontend && npm run dev`. Course lesson progress, stars, XP, streaks, and daily quests are stored by the backend. A lesson passes at 600/1000 (1 star), and only a pass unlocks the next lesson; a run under 600 is still recorded and counts toward the streak and daily quests. The server scores a drill run from the first answer to each exercise in that run, ignoring any score the browser sends; it refuses the run if an exercise has no answer (`run_incomplete`) or the answers are more than 2 hours old (`run_expired`). Only lesson-run answers write `user_exercise_attempts`; weak-note review answers are saved to `course_lesson_attempts` only, so they never enter a run score but still count for accuracy and the streak. Lessons completed before this rule stay completed. Curriculum exercises and golden MIDI sequences use the existing conditional JSON type (JSONB on PostgreSQL, JSON in the default SQLite setup).

Recommended review uses each skill's last 20 answers, combining course lesson answers and per-note practice results for octave-qualified notes such as C4 and C5. The strength is recent accuracy multiplied by a 30-day half-life since the last answer. Review is due below 0.70 strength with at least five answers. Mastered requires at least ten answers and strength of 0.90 or higher.

Progress mistakes, adaptive practice and the teacher's weakest-note list share the same review-due rule and rank notes by strength. Adaptive practice uses unlocked lessons and draws its confidence rounds from Mastered notes. The teacher's overall struggling flag uses student-wide 30-day accuracy with a 20-answer minimum. It determines when the teacher sees the weakest-note list.

The legacy `/course/mistakes` and `/course/targeted-practice` endpoints use exercise-item scheduling for the older course. Mistakes orders tracked items by their stored item mastery and due date. Targeted practice uses item mastery below 0.80, recorded errors and confusion pairs to select weak items, plus separate due and strong items. These item-level rules support the legacy exercise flow.

Rhythm recommendations used keys like `rhythm_tap:half`. They now use a separate skill for each rhythm unit's drills lesson (Units 3, 4, 8 and 9), and review opens that lesson. Each rhythm answer measures the whole tap pattern. The unit label names its teaching focus. Rhythm mastery reads course lesson answers by lesson ID. Per-note practice results feed note mastery only.

On the local verification account, the old list included quarter and half rhythm items with four and three answers. The new list has C4 (15 answers), D4 (6) and E4 (9). Both rhythm drills are below the five-answer minimum.

Placement records one `course_lesson_attempts` row per answer with step `placement`, the unit's drills lesson ID, correctness and the answer timestamp. The target is the octave-qualified note or `rhythm`. Placement leaves `user_exercise_attempts` for lesson runs.

The seed input is [section_one_seed.json](backend/app/db/section_one_seed.json); its contract is [section_one_seed.schema.json](backend/app/db/section_one_seed.schema.json). Each unit adds one note or rhythm concept before its drills and song.

## Phase F course flow

- **F1 · Lesson runs.** Passing requires 600 out of 1000. The server scores Section 1 drills from the first answer to each exercise in that run. Earlier completions keep their access.
- **F2–F3 · Mastery and review.** Mastery combines the latest 20 answers per skill and decays with a 30-day half-life. Progress, adaptive practice, course review and the teacher's weakest-note list use the same review-due rule. The legacy exercise-item exceptions are described above.
- **F4 · Path and Continue.** The course API supplies the lesson states, review list and Continue target used by Course and Dashboard. A review of three or more due skills takes priority before the first review completion of the learner's local day. Older under-600 completions keep their access and stay outside passed-unit totals.
- **F5 · Placement.** New learners can take the check or start Unit 1. The check uses existing drills and stops at the first miss or after placing Units 1–8. A rhythm answer needs one tap per sounded note, each within the drill's inclusive tolerance of 100 ms early or late in Section 1. Retaking before a real lesson run replaces the placement when the check finishes. The answers from every check remain in history. Placed drills and songs unlock the path without scores, stars, XP or quest progress. Their answer records count toward accuracy, mastery and streaks. One or two answers on a skill show “Not enough data yet.” A future real run earns its own score, stars and completion.

## Known issues

- Song scores are computed by the client. The server checks the 0–1000 range.
- Per-answer scoring checks the note or rhythm timing reported by the browser. The server cannot independently verify what was played.
- The old CourseLesson screen (used when Section 1 is unseeded and the ear-first path is the fallback) logs run and review answers with the same `find`/`name` steps. Its score still uses accuracy over all of its answers.
- If the backend is unavailable while restoring a login session, the auth provider can sign the learner out. A course request that fails during an active session shows Retry.

## Checks

```bash
cd backend
source .venv/bin/activate
pytest -q
```

The MinIO storage test skips when MinIO is not available. To build the frontend and run its note-service check:

```bash
cd frontend
npm run build
npm run test:notes
```

The Section 1 scoring and gamification checks are:

```bash
cd backend
source .venv/bin/activate
pytest -q app/tests/unit/test_section_one_seed.py app/tests/unit/test_gamification.py

cd ../frontend
npm run test:learning
```

Run migrations from the backend directory with `alembic upgrade head`; the root `alembic.ini` points to this same migration history. Migration `i0b1c2d3e4f5` removes the life-counter columns from `user_stats` and creates `user_exercise_attempts`.
