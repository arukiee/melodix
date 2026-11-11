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

# XP per session = round(accuracy * XP_PER_ACCURACY_POINT)
XP_PER_ACCURACY_POINT = 1.5

# Phases in learning order
PHASES = (1, 2, 3)  # 1=melody, 2=chords, 3=two-hands
