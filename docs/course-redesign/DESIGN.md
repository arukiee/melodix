# Course redesign: design

The approved design for the new Section 1 course. Decisions and their reasons are in [DECISIONS.md](DECISIONS.md), and what is built is in [STATUS.md](STATUS.md).

Melodix uses its own names, text, art and sounds. We follow common teaching mechanics (short cards, hearing before naming, falling notes), but we copy no other app's text, art, characters, sounds or lessons.

## Teaching order

| Unit | New notes | New durations |
|---|---|---|
| 1 | C D E | quarter notes |
| 2 | F G | first holds (half note) |
| 3A | staff reading of C D E | rest |
| 3B | staff reading of F G | whole note |

- **New notes:** each one is explored (tap and hear, unscored), then identified, then mixed with the notes already known.
- **One demand at a time:** each scored phrase adds only one new demand.
- **New durations:** each one (half, whole, rest) gets an explore step, then a scored step on its own.

## Exercise types

- **Explore and hear.** Writes nothing: no attempts, no XP, no mastery.
- **Find by name.**
- **Find by sound.**
- **Name by sound.**
- **Staff reading.** From Unit 3, as its own exercise type.
- **Pattern playback.** 3 to 5 notes, untimed.
- **Falling-note phrases.**

## Falling notes

Notes fall from above onto a mini keyboard that shows only the keys learned so far.

- **Blocks:** each block sits in its key's lane, and its height is proportional to its beats. Rests are gaps.
- **Starting:** a count-in comes first, and the next key is highlighted.
- **Holding:** a block fills while its key is held.
- **Flow:** a wrong note never stops the flow. The learner can pause and restart.
- **Speed:** practice runs slow (45 BPM), and the scored take runs at 60 BPM.
- **Accessibility:** a reduced-motion version exists, and nothing relies on colour alone.

## Timing

- **Clock:** one audio clock drives both the animation and the scoring.
- **Hidden tab:** the take pauses when the tab is hidden.
- **Calibration:** none in the pilot, because tap-based calibration would remove the learner's own timing bias. Real tap-to-sound latency on a phone is measured separately.

## Scoring

The server scores from recorded press and release events.

- **Capture window for a note's start:** ±250 ms in Units 1 and 2, ±200 ms in Unit 3, and ±150 ms after that.
- **Result labels:** correct, wrong_pitch, early, late and missed. "Correct" means the right pitch within ±100 ms. These labels don't change without the owner's approval.
- **Hold:** hold accuracy is a separate, nullable measurement (held_ms and hold_accuracy on practice_note_results). For beginners the tolerance is max(150 ms, 0.30 × the note's length).
- **Phrase points:** 0.55 × pitch + 0.30 × timing + 0.15 × hold. With microphone input it's pitch and timing only, rescaled, and there is no hold grade.
- **Pass mark:** a lesson passes at 600 of 1000.
- **One accuracy:** accuracy is defined the same way everywhere.

## Write paths

| Answer | Writes |
|---|---|
| Explore card | nothing |
| Single answer | 1 course_lesson_attempts + 1 user_exercise_attempts |
| Untimed pattern of N notes | N course_lesson_attempts + 1 user_exercise_attempts |
| Falling phrase or scored hold | 1 course_attempts parent + 1 user_exercise_attempts + N practice_note_results |
| Review or placement answer | never user_exercise_attempts |

Mastery and teacher accuracy count each answer once. Parent rows that have linked note results are excluded. The invariant tests stay.

## Compatibility

- **Legacy learners:** anyone with an existing Section 1 answer or run, or a completed or placed lesson, stays on the legacy path.
- **Who sees the pilot:** only allowlisted test accounts (`COURSE_PILOT_STUDENT_IDS`).
- **Placement:** hidden for pilot accounts.
- **Review, adaptive and targeted practice:** never send a pilot learner into legacy lessons.

## Teacher view

Show "Timing practice needed" instead of the generic "struggling" label only when both of these are true:

- accuracy is below 70%;
- every miss is a timing error on the right pitch, inside the capture window.

The accuracy number underneath stays the same.

## Songs

- **Source:** public-domain tunes only.
- **Placement in the course:** each song comes only after all of its notes have been taught.

## Pilot cards

- **Unit 1:** 12 cards. Explore C, then find C. Explore D, find D, then find C by sound. Explore E, find E, then name D by sound. A shown pattern of C D E, then a heard one. A guided falling phrase of C D E, then a scored one.
- **Unit 2:**
  - Explore F, find F, then hear the difference between E and F.
  - A shown pattern of E F E.
  - Explore G, find G, then name G by sound.
  - A shown pattern of E F G, then a falling phrase of E F G.
  - Explore the hold, then a scored hold on G (half note), then a falling phrase of E F G with G held.
- **Units 3A and 3B:** staff reading split into C D E and F G. Rest and whole-note demos come before any scoring.
