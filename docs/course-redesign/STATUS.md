# Course redesign: status

Last updated 2026-12-20. All commits are local on main and not pushed.

## Done

| Step | Commit | What |
|---|---|---|
| 1a | bea2204a | Path-selector refactor (no change in behaviour) |
| 1b | defbaf07 | Pilot Unit 1 content and navigation, behind the allowlist |
| A | 0da08fe7 | Test isolation for the BPM test |
| 3 | 9f82a62a | Allowlist read from `COURSE_PILOT_STUDENT_IDS` |
| sound | 53104891 | Bundled FluidR3 piano samples |
| 2a | 40515c11 | Pilot seeder, migration `q8d9e0f1a2b3` (credit column), saved answers and run score |
| 2b | 1d24ff26, 18459d8f | Cards 1 to 10 playable on a five-key keyboard, letter names, Got it / Almost / Try again |
| 2c | 899456c7 | Falling-note cards 11 and 12, with the hold bar, and card 12 scored on the server |

**Checked in the browser** with the test account `pilot-test@example.com`, and compared with the database:
- run 1 scored 778 (1 star);
- run 2 scored 857 (2 stars);
- only the first answer per card was saved;
- no XP or progress rows were written.

## Different from the design (open)
- **Falling-phrase write path.** The design says 1 `course_attempts` parent + 1 `user_exercise_attempts` + N `practice_note_results`. Card 12 writes N `course_lesson_attempts` (step `falling_phrase`) + 1 `user_exercise_attempts` instead, which is the same as the untimed patterns.
- **Where timing is measured.** The design says the server scores from recorded press and release events. The browser sends each note's timing error in ms, and the server applies the window.
- **Hold is not scored.** The 0.55 / 0.30 / 0.15 phrase points aren't used yet. `held_ms` and `hold_accuracy` aren't stored.
- **Clock.** The animation and timing use `performance.now()`, not the audio clock.
- **Missing take features.** A hidden tab doesn't pause the take, and there's no slow 45 BPM practice, no pause button and no highlighted next key.
- **Run size.** The pilot run is scored out of 7 cards (cards 4, 5, 7, 8, 9, 10 and 12).

## Not started
- Units 2, 3A and 3B.
- The "Timing practice needed" teacher label.
- Phone tap-to-sound latency measurement.
- Hold length in song practice.

## Open questions
- **Pattern weight.** With 7 scored cards, four singles right and nothing else now scores 571 and fails. Five right cards out of seven pass at 714. Is equal weight per card right?
- **Note lengths in song practice.** Should song practice show note lengths?

## Known issues (not fixed)
- **Lesson lookup bug:** a uuid5/UUIDType mix-up breaks lookups in the lesson endpoints.
- **Logged out when the backend is down:** the app logs you out if the backend is down when the page loads.
- **`npm run test:notes`:** this frontend test script fails.
- **Backend test suite:** 31 tests fail that were already failing before the redesign (auth, lessons, profile, MinIO, celery, dashboard, spotify).
- **Sign-up page:** it goes blank on a 422 error, and sign-up rejects `.test` email addresses.
