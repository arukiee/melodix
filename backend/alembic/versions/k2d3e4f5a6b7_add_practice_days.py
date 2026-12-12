"""Move practice time to one row per student per local day (practice_days).

Carries over today's Phase A counter from user_stats, backfills earlier days from past
song sessions saved before the live clock started (see app.services.practice_time), then drops
the two user_stats columns.
"""

import logging

from alembic import op
import sqlalchemy as sa

import app
from app.services.practice_time import clock_cutover, seconds_by_day_from_sessions

revision = "k2d3e4f5a6b7"
down_revision = "j1c2d3e4f5a6"
branch_labels = None
depends_on = None

log = logging.getLogger("alembic.runtime.migration")

user_stats = sa.table(
    "user_stats",
    sa.column("user_id"),
    sa.column("practice_seconds_today", sa.Integer),
    sa.column("practice_date", sa.Date),
)
practice_days = sa.table(
    "practice_days",
    sa.column("user_id"),
    sa.column("local_date", sa.Date),
    sa.column("seconds", sa.Integer),
)
practice_sessions = sa.table(
    "practice_sessions",
    sa.column("user_id"),
    sa.column("created_at", sa.DateTime),
    sa.column("duration_seconds", sa.Integer),
)


def upgrade() -> None:
    op.create_table(
        "practice_days",
        sa.Column("user_id", app.models.json_type.ConditionalUUID(), nullable=False),
        sa.Column("local_date", sa.Date(), nullable=False),
        sa.Column("seconds", sa.Integer(), nullable=False, server_default="0"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id", "local_date"),
    )
    conn = op.get_bind()

    carried = conn.execute(
        sa.select(user_stats.c.user_id, user_stats.c.practice_date, user_stats.c.practice_seconds_today)
        .where(user_stats.c.practice_date.isnot(None), user_stats.c.practice_seconds_today > 0)
    ).all()
    rows = [{"user_id": u, "local_date": d, "seconds": s} for u, d, s in carried]
    # Sessions saved once the live clock could be running would double count, so stop the backfill there.
    cutover = clock_cutover(min((d for _, d, _ in carried), default=None))

    sessions = conn.execute(sa.select(
        practice_sessions.c.user_id, practice_sessions.c.created_at, practice_sessions.c.duration_seconds
    )).all()
    backfill, counts = seconds_by_day_from_sessions(sessions, cutover=cutover)
    rows += [{"user_id": u, "local_date": d, "seconds": s} for (u, d), s in backfill.items() if s > 0]
    if rows:
        op.bulk_insert(practice_days, rows)
    log.info("practice_days: carried %d clock days, backfilled %d days; %s", len(carried), len(backfill), counts)

    with op.batch_alter_table("user_stats") as batch:
        batch.drop_column("practice_date")
        batch.drop_column("practice_seconds_today")


def downgrade() -> None:
    with op.batch_alter_table("user_stats") as batch:
        batch.add_column(sa.Column("practice_seconds_today", sa.Integer(), nullable=False, server_default="0"))
        batch.add_column(sa.Column("practice_date", sa.Date(), nullable=True))
    conn = op.get_bind()
    latest = sa.select(practice_days.c.user_id, sa.func.max(practice_days.c.local_date).label("d")).group_by(practice_days.c.user_id).subquery()
    for user_id, local_date, seconds in conn.execute(
        sa.select(practice_days.c.user_id, practice_days.c.local_date, practice_days.c.seconds)
        .join(latest, sa.and_(latest.c.user_id == practice_days.c.user_id, latest.c.d == practice_days.c.local_date))
    ).all():
        conn.execute(user_stats.update().where(user_stats.c.user_id == user_id)
                     .values(practice_seconds_today=seconds, practice_date=local_date))
    op.drop_table("practice_days")
