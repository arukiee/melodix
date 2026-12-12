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
