"""Single source of truth for mastery and progress thresholds.

Import from here everywhere; never hardcode these values.
"""

MASTERY_ACCURACY_THRESHOLD = 85       # % rolling average to master a phase
MASTERY_TEMPO_THRESHOLD = 90          # % of target BPM required (ignored when song has no target BPM)
MASTERY_MIN_SESSIONS = 3             # sessions needed before a phase can count as mastered
MASTERY_ROLLING_WINDOW = 3           # number of recent sessions used for rolling average

STREAK_RESET_HOURS = 36              # grace window before streak resets (allows timezone drift)

NEED_REVIEW_ACCURACY_BELOW = 70      # student flagged "needs review" when rolling avg drops below this
FALLING_BEHIND_INACTIVE_DAYS = 7     # days without a session to be flagged "falling behind"

# Teacher class list. Days are whole local days (student's stored offset) since student_summary's last_active.
STATUS_ACTIVE_MAX_DAYS = 2           # 0-2 days: Active (one rest day between practices is normal)
STATUS_SLOWING_MAX_DAYS = 6          # 3-6 days: Slowing down; 7+ days: Inactive (a whole weekly lesson cycle missed)
# Never any recorded activity: Not started.
STRUGGLING_ACCURACY_BELOW = NEED_REVIEW_ACCURACY_BELOW  # only when accuracy exists (>= 20 answers in 30 days)

# XP per session = round(accuracy * XP_PER_ACCURACY_POINT)
XP_PER_ACCURACY_POINT = 1.5

# Phases in learning order
PHASES = (1, 2, 3)  # 1=melody, 2=chords, 3=two-hands

# Course path (Phase F). A lesson passes at 1 star; a run's drill answers expire after this many hours.
PASS_SCORE = 600
RUN_WINDOW_HOURS = 2

MASTERY_HALF_LIFE_DAYS = 30
SKILL_ANSWER_WINDOW = 20
SKILL_MIN_ANSWERS = 5
SKILL_MASTERED_MIN_ANSWERS = 10
SKILL_REVIEW_BELOW = NEED_REVIEW_ACCURACY_BELOW / 100
SKILL_MASTERED_STRENGTH = 0.90

# Song mistake patterns (services/song_patterns.py). Weak itself is skill_strength's rule above.
SONG_MIN_SESSIONS = 3                # no song patterns before 3 sessions ...
SONG_MIN_NOTE_RESULTS = 50           # ... and 50 note results on the song
SONG_BAR_MIN_SESSIONS = 2            # a bar must be played in 2 sessions before it is judged
SONG_RELATIVE_GAP = 0.15             # a leap class or hand must also be 15 points below the comparison
SONG_HAND_MIN_ANSWERS = 20           # per hand
SONG_SESSION_MIN_TIMED = 5           # timed notes a session needs for its tempo drift to count
SONG_TEMPO_DRIFT = 0.05              # 5% faster or slower than the song across sessions: rushing / dragging
SONG_BAR_TIMING_MS = 150             # a bar is early/late when its median offset (pace removed) passes this ...
SONG_BAR_TIMING_SHARE = 0.70         # ... and 70% of its timed notes are on that side
SONG_CONFUSION_MIN = 3               # same expected/played pair at least 3 times ...
SONG_CONFUSION_SHARE = 0.30          # ... and at least 30% of that note's mistakes
