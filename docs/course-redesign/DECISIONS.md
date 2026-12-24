# Course redesign: decisions

Newest first. Each entry gives the decision and why.

## 2026-12-17: Card 12 counts a note when it's the right key within 0.25 s of the line; hold is shown, not scored
On-screen taps tend to land late, and the song player's 150 ms window would fail most beginners. A quarter second matches the design's Unit 1 capture window. Hold feedback ("Held right", "Let go early", "Held too long") uses the shared `holdResult` check, so songs and the course judge holds the same way. The owner left the choice to us ("whatever feels right").

## 2026-12-17: Pilot run score is the average credit over the scored cards
Score = sum of credit ÷ number of scored cards × 1000, with a pass at 600 and stars at 600, 800 and 950. A single answer gives 0 or 1. A pattern or falling phrase gives the share of notes that are right, stored in the new nullable `user_exercise_attempts.credit` column. Only the first answer to each card in a run counts. Retries are judged on screen and never saved.

## 2026-12-17: A pilot run saves a run only
A finished pilot run writes one `course_lesson_runs` row. There's no progress row, no XP and no quests, so the trial never changes a learner's main course.

## 2026-12-17: Learners see letter names and simple feedback
The server keeps the 0 to 1000 score and the 600 pass mark. On screen, learners see letter names (C, D, E) and "Got it", "Almost" or "Try again", with stars at the end.

## 2026-12-17: Piano sound is bundled
We bundle FluidR3 piano samples C3 to C6 (CC BY 3.0, credited in `frontend/public/soundfonts/fluidr3/README.md`), about 0.9 MB, instead of loading from a CDN. That keeps the app free and local. Notes outside that range play the nearest sample, pitched up or down.

## 2026-12-17: Pilot access comes from an environment variable
`COURSE_PILOT_STUDENT_IDS` holds comma-separated account IDs and is empty by default, so nobody sees the pilot. It's never stored in committed files.

## 2026-12-17: One folder, one pair of servers
All work happens in the main folder on main, with no worktrees. The app runs on 5174 for the frontend and 8000 for the backend only.

## Earlier (approved course design)
- **No tap calibration in the pilot.** It would hide the learner's own timing bias.
- **Hold is its own nullable measurement.** It never changes the result labels.
- **Result labels stay as they are.** correct, wrong_pitch, early, late and missed don't change without the owner's approval.
- **Songs:** public-domain tunes only, and nothing copied from other apps.
