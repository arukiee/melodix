# Section 1 · 25 units

Local Chrome against the production frontend on 127.0.0.1:5219 and FastAPI on 8259. Two synthetic email accounts used a fresh SQLite database. The ordinary preview and student records were left alone. Local rules supplied coach text. No external model or physical instrument was used.

## Signed-in checks

- **Beginner** — Sign up → Student → I’ve never played before → no piano → 10 minutes → Finish. Home retained 0/10 and Start Unit 1: Hot Cross Buns after reload and a new login. [Unit 1](hot-start.png) re-asked D after other activities when C was played instead. A short E prompted a longer hold. The independent reading check earned [1000, three stars and 25 XP](first-result.png).
- **Placement** — A separate Advanced student opted into the note check. Two correct C answers and a wrong response to D produced [Unit 2](placement.png). Home after reload showed 0 XP and opened Mary Had a Little Lamb.
- **Legacy boundary** — For the beginner, fill missing progress through Unit 10 with synthetic completed rows and add eight incorrect find attempts each for C4, D4 and E4. Home → Continue Learning opened /course/review. Six correct find/name rounds → Finish review → reload Home → Continue Learning opened [Unit 11](resume.png). The underlying path still has two lessons per unit.
- **Middle** — Extend synthetic progress through Unit 13 drills. Home → Continue Learning → Play Lightly Row → Go to full song. At 390 × 844, [Wait](wait.png) stayed on note 2 during a 5.3 s pause. Both Wait and [Slow](slow.png) scored 1000 in practice. Slow showed 4–3–2–1 over 4.502 s. The 32 beats at 53⅓ BPM lasted 36 s, including 4.5 s for the last C4. Release was dispatched at 36.047 s and the result appeared at 36.095 s. Neither practice run created a course run.
- **Finish** — Extend synthetic progress through Unit 25 drills. Home → Continue Learning → Play Stepping Stones → Go to full song → Standard → [Play now](final-play.png) at 1280 × 900. At 80 BPM the four-count took 3.000 s. E4 instead of D4 on note 9 gave 978, 31/32 pitches, 32 on time, three stars and 35 XP. Review tricky phrases opened [only phrase 3](review.png). Play D4 F4 G4 B4 → Back to results → Try again → Standard. The [retry](retry.png) scored 1000 with no additional XP. Release at 24.048 s preceded the result at 24.124 s. Across those two runs SQLite contained 63 correct song answers and one D4/E4 mismatch. Explore Library opened /library. [Course after reload](path.png) showed 2/2 for Unit 25. A new login showed Section 1 complete and 60 total XP. Synthetic progress rows did not grant XP. After removing a stale coach instruction to advance, a further [clean replay](complete.png) confirmed the final screen offered Library and no phantom lesson. The three runs together stored 95 correct answers out of 96.

Times are browser DOM and input event measurements. Automated on-screen presses used the installed Chrome browser with audio output disabled. The seed tests check the authored arrangements, including octave, rests, timing and phrase boundaries against drill and song data. Keyboard tests check the same notes against shared bindings. These checks do not certify audible playback, physical key rollover, MIDI, mic, or a continuous human run of all 50 lessons.

## Reproduce locally

Use a new empty temporary directory for each run and installed project dependencies. Run the API and preview in separate shells with the same temporary paths. The test database must be separate from the preview database.

```sh
mkdir -p /tmp/mx25-path
cd backend
export DATABASE_URL=sqlite:////tmp/mx25-path/path.db ENVIRONMENT=test
venv/bin/alembic upgrade head
venv/bin/python -m app.db.seed_section_one
SECRET_KEY=$(openssl rand -hex 32) FRONTEND_ORIGIN=http://127.0.0.1:5219 OLLAMA_HOST=http://127.0.0.1:1 venv/bin/python -m uvicorn main:app --host 127.0.0.1 --port 8259
```

```sh
cd frontend
for s in notes learning result songrun; do npm run test:$s; done
VITE_API_URL=http://127.0.0.1:8259 npm run build -- --outDir /tmp/mx25-path/dist
node_modules/.bin/vite preview --host 127.0.0.1 --port 5219 --strictPort --outDir /tmp/mx25-path/dist
```

```sh
cd backend
export DATABASE_URL=sqlite:////tmp/mx25-path/regression.db ENVIRONMENT=test
venv/bin/python -m pytest -q app/tests/unit/test_{section_one_seed,course*,placement,skill_mastery}.py
venv/bin/python -m pytest -q app/tests/unit
```

Frontend suites passed 4 + 11 + 9 + 14 tests. TypeScript and Vite built successfully with chunk and import warnings. The focused backend suite passed 112 tests, included in the 290 passing backend unit tests (eight warnings).

## Standard song scoring

The production build on 127.0.0.1:5220 used an isolated API on 8260. Two new students completed signup and onboarding. Test progress brought them to their song lessons. Browser automation dispatched on-screen piano events in Chrome. Neither the ordinary preview nor a real learner database was migrated.

**Contract.** POST `/api/v1/course/lessons/{slug}/standard` with the version from the lesson and a timing tolerance of 100, 150 or 250 ms. The server checks access, creates a take for this learner and lesson and binds the tempo, meter and golden notes by digest. Standard begins its count-in after the response. Wait and Slow never request a take.

POST `/api/v1/course/lessons/{slug}/complete` with `performance` containing the take UUID, elapsed milliseconds and an ordered list of presses. Each press has a consecutive ID, exact MIDI pitch and down/up times from the first downbeat using the same monotonic clock. A null release means the key-up was unobserved. It earns no hold assessment. The API checks the full song and count-in have had time to elapse, limits take age and checks key order, repeated-key overlaps and bounds. A missing performance, empty events, supplied score or supplied outcomes cannot produce a song grade.

The shared sequence aligner uses Course costs of 0.75 per gap and 1 for any wrong pitch, including an octave error. Onset proximity breaks equal-cost paths. Pitch contributes 700 points and onset timing 300, divided by expected notes. Timing credit is independent of pitch. Extra presses and short/long holds inform feedback only. Hold thresholds follow the existing piano feedback rules. Scores of 600, 800 and 950 earn one, two and three stars.

The API serializes completion, stores raw evidence and the response in `course_song_takes`, and writes a run with the same UUID, note answers, progress, XP and quests in one transaction. Identical retries return the saved response. A changed replay is rejected. Pre-migration runs have no fabricated evidence.

### Signed-in evidence

- **Unit 25** — Home → Continue Learning → Play Stepping Stones → Go to full song → Standard → [Play now](standard-final-play.png). Playing E4 instead of D4 on note 9 produced 978/1000, 31 correct pitches, 32 on time, three stars and 35 XP. Review tricky phrases opened [phrase 3](standard-review.png). D4 F4 G4 B4 → Back to results → Try again → Standard → [clean result](standard-complete.png) earned 1000/1000 and zero further XP. [Reloaded path](standard-path.png) showed 2/2. Fresh login showed 35 XP and Explore Library. Each completion was also sent a second time with identical evidence and returned the same response. Score-only submissions of 1000 got HTTP 422 twice. SQLite contained two runs and 63 correct answers in 64.
- **Unit 1** — Home → Continue Learning → Play Hot Cross Buns → Go to full song → Standard. After 17 correct notes the browser test discarded the successful HTTP response. [Unconfirmed save](standard-unconfirmed.png) → Try saving again → [confirmed result](standard-recovered.png) restored 1000/1000. Reloaded Home showed Unit 2 drills and 35 XP. SQLite contained one run and 17 answers for this learner. On a separate database copy two concurrent sessions completing one new take got the same receipt and added exactly one run.
- **Upgrade** — Fresh SQLite migration and seed succeeded. Upgrading a separate populated SQLite copy from `r9e0f1a2b3c4` preserved every value across 4 runs, 70 progress rows and 156 answers. The new table was empty. Downgrade would discard recording evidence and receipts. Back up before migrating.

### Regression results

Repeat the local setup above using disposable data. For the Standard check substitute ports 8260 and 5220, database `standard.db` and output folder `graded`. Use a separate migrated SQLite database for the benchmark suite. From backend with the venv active and test environment variables set, run the following.

```sh
export DATABASE_URL=sqlite:////tmp/mx25-path/tests.db ENVIRONMENT=test
venv/bin/alembic upgrade head
venv/bin/python -m pytest -q app/tests/unit/test_{section_one_seed,course*,placement,skill_mastery}.py
venv/bin/python -m pytest -q app/tests
```

118 focused checks passed, included in 372 passing app tests. From frontend, `for s in notes learning activity time result scoring songrun; do npm run test:$s; done` passed all seven scripts (44 Node tests plus the scoring assertion script). TypeScript and Vite production build passed with bundling warnings.

## PostgreSQL and legacy regression checks

**PostgreSQL 16 with pgvector passed.** On an isolated loopback container, one empty database migrated straight to s0f1a2b3c4d5. A second stopped at r9e0f1a2b3c4 and received the 25 songs, two synthetic students, two profiles, two gamification rows, three runs, three progress records and three answers. Ordered whole-row checksums and counts matched across all seven tables after upgrade and after restoring the pre-upgrade custom-format pg_dump into another empty database. Readiness returned 503 with migration guidance for the restored old schema and 200 on the upgraded database.

**Signed-in run.** The production build at 127.0.0.1:5221 used FastAPI on 8261 and the upgraded database. A returning synthetic student with Unit 1 drills complete went through Home → Continue Learning → Hot Cross Buns → Go to full song → Standard → [Play now](pg-retry.png). The browser played 17 on-screen notes. The test dropped the response after commit. [Try saving again](pg-unconfirmed.png) recovered [1000/1000 and 35 XP](pg-recovered.png). Reload showed Unit 2 drills and 55 XP including the 20 already on record. A second pg_dump and pg_restore after scoring preserved all eight tables including the take. The restored run joined to its 17 presses and 35 XP receipt. This tests database recovery only. It does not restore private recording objects.

**Transaction checks.** In a separate fresh-schema database two independent PostgreSQL sessions raced each submission. Identical data returned 200 twice with one 1000-point run. Changed data returned one 200 and one 409. In this execution the wrong pitch won the race and scored 959. Both trials produced one progress attempt, 17 answers and 35 XP. Each trial first rejected a score-only submission (422), another learner and another lesson (both 404), then injected a failure after flush and rolled back. No result, event evidence, song progress, note answers, run or XP survived the failed transaction. The retry succeeded. These races used the API functions and backdated synthetic starts, independent of the real-time browser check.

To repeat from backend, use a new disposable PostgreSQL database named mx_course_test on 127.0.0.1. Set DATABASE_URL to that database, with psycopg2 and pgvector installed. The test writes synthetic users and plays. It refuses other database names and non-loopback hosts.

```sh
export ENVIRONMENT=test
venv/bin/alembic upgrade head
venv/bin/python -m app.db.seed_section_one
venv/bin/python -m app.tests.integration.course_postgres
```

**Legacy baseline and fixes.** Before these edits, the clean legacy run reproduced 60 passes, 25 failures, 5 setup errors and 2 skips. Running auth, profile, lessons and dashboard flows separately gave 28 passes and three failures. This was the pre-fix working tree. There was no separate commit of the pre-scoring tree. Source comparison with HEAD 5e6cf661 confirmed that both the global overrides and missing lesson creation role check predated this scoring pass.

- Importing the Spotify test module replaced auth and database dependencies for unrelated tests. Removing the overrides restored real registration, login, profile and lesson persistence. Registration and profile passed in isolation without changing their production handlers. The Google tests now substitute only the external verification call at its current service boundary. Live Google OAuth was not exercised.
- The rate-limit test exhausted the same student's join allowance used in a later classroom scenario. It now uses its own student. Production limits remain five attempts per minute. Fresh PostgreSQL API checks verified student and teacher registration, onboarding, goal persistence after login, class join and unrelated teacher denial.
- Student lesson creation really returned 201 without teacher authorization. Writes now require the existing teacher/admin dependency. Unpublished lessons are restricted to the owner and administrators across lists, ID and slug lookups and progress. PostgreSQL and API tests checked private draft access.
- The BPM tests now feed a real generated 120 BPM click track and empty samples into detect_bpm. They previously mocked a nonexistent loader. Search no longer assumes an active Spotify provider. Tests exercise exact local catalog identity and the upload fallback with and without a provider ID. No external provider success is claimed.
- The old Celery health URL returned 404. The integration test checks the supported /health/ready Redis status, actual worker ping and the real task result. Readiness also queries the scoring evidence table so a pre-scoring schema cannot report ready.

**Commands.** From backend, run the app suite against a migrated disposable SQLite database. The separate legacy suite creates its own temporary SQLite database. Run a local Celery worker with Redis on separate broker and result databases. Use an empty disposable loopback MinIO instance with MINIO_REQUIRED=true and a bucket starting with mx-test-. The pgvector option requires a locally cached pgvector/pgvector:pg16 image. The frontend commands above remain unchanged.

```sh
venv/bin/python -m pytest -q app/tests
# In a separate shell with the same disposable Redis configuration
venv/bin/python -m celery -A app.celery_app:celery_app worker --pool solo -I app.tasks.maintenance.health_check
# In the test shell
RUN_LOCAL_MINIO=1 RUN_PGVECTOR_UPGRADE=1 venv/bin/python -m pytest -q -rs tests
```

**Final results.** App tests passed 372/372 with eight warnings. The isolated legacy suite passed 92/92 with 117 warnings, no skips and no setup errors. The seven frontend scripts passed (44 Node tests plus 21 scoring assertions). TypeScript and the production bundle passed. These checks used temporary dependencies for Celery and psycopg2, Redis 7, MinIO and PostgreSQL 16 with pgvector.

**Remaining release boundary.** Verify a consistent restore of the database together with the private recording bucket. The database snapshots and isolated bucket lifecycle checks are separate. Browser events cannot prove a human played the notes. No physical MIDI, acoustic mic, rendered audio or public OAuth checks were performed here.
