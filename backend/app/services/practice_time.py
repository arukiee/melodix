"""Practice time: one row of seconds per student per local day (practice_days)."""

from collections import defaultdict
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import func
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.models.practice_day import PracticeDay

# A single saved song session longer than this is treated as bad data, not practice.
MAX_SESSION_SECONDS = 3 * 3600


def clock_cutover(first_clock_date):
    """Earliest instant the live clock could have recorded for local date D: D 00:00 at UTC+14."""
    if first_clock_date is None:
        return None
    return datetime.combine(first_clock_date, datetime.min.time(), timezone.utc) - timedelta(hours=14)


def add_practice_seconds(db: Session, user_id, local_date: date, seconds: int) -> None:
    """Atomic increment, so two concurrent clock posts can't overwrite each other."""
    insert = pg_insert if db.get_bind().dialect.name == "postgresql" else sqlite_insert
    stmt = insert(PracticeDay).values(user_id=user_id, local_date=local_date, seconds=seconds)
    db.execute(stmt.on_conflict_do_update(
        index_elements=["user_id", "local_date"],
        set_={"seconds": PracticeDay.seconds + stmt.excluded.seconds},
    ))


def seconds_on(db: Session, user_id, local_date: date) -> int:
    row = db.get(PracticeDay, (user_id, local_date))
    return row.seconds if row else 0


def total_seconds(db: Session, user_id) -> int:
    return db.query(func.coalesce(func.sum(PracticeDay.seconds), 0)).filter(PracticeDay.user_id == user_id).scalar()


def seconds_by_day_from_sessions(sessions, cutover=None):
    """Turn past song sessions into seconds per (user, UTC day) for the one-off backfill.

    sessions: iterable of (user_id, created_at, duration_seconds); created_at is when the session was
    saved, so it is the end of the played interval. Overlapping intervals of one user count once and
    intervals are split at UTC midnight (no student timezone is known for old rows). Sessions saved at
    or after `cutover` (when the live clock may already have counted the same time) are left out.
    Returns (seconds_by_key, counts).
    """
    counts = {"sessions": 0, "skipped_missing_or_zero": 0, "skipped_too_long": 0,
              "skipped_after_cutover": 0, "overlap_seconds_removed": 0}
    intervals = defaultdict(list)
    for user_id, created_at, duration in sessions:
        counts["sessions"] += 1
        if created_at is None or not duration or duration <= 0:
            counts["skipped_missing_or_zero"] += 1
            continue
        if duration > MAX_SESSION_SECONDS:
            counts["skipped_too_long"] += 1
            continue
        end = created_at if created_at.tzinfo else created_at.replace(tzinfo=timezone.utc)
        if cutover is not None and end >= cutover:
            counts["skipped_after_cutover"] += 1
            continue
        intervals[user_id].append((end - timedelta(seconds=duration), end))

    result = defaultdict(int)
    for user_id, spans in intervals.items():
        merged = []
        for start, end in sorted(spans):
            if merged and start <= merged[-1][1]:
                counts["overlap_seconds_removed"] += int((min(end, merged[-1][1]) - start).total_seconds())
                merged[-1] = (merged[-1][0], max(merged[-1][1], end))
            else:
                merged.append((start, end))
        for start, end in merged:
            while start < end:
                next_midnight = datetime.combine(start.date() + timedelta(days=1), datetime.min.time(), timezone.utc)
                piece_end = min(end, next_midnight)
                result[(user_id, start.date())] += int((piece_end - start).total_seconds())
                start = piece_end
    return dict(result), counts
