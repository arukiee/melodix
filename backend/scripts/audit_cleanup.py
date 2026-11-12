"""Audit and optionally clean the local Melodix database.

The command always creates a SQLite backup before changing data. It defaults to
dry-run mode; pass --apply only after reviewing the logged deletion candidates.
"""

from __future__ import annotations

import argparse
import logging
import shutil
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import text

from app.core.database import SessionLocal, engine

LOGGER = logging.getLogger("melodix.cleanup")


def _database_path() -> Path:
    database = str(engine.url.database or "")
    if not database or database == ":memory:":
        raise RuntimeError("Cleanup requires a file-backed SQLite database.")
    return Path(database).resolve()


def _audit(db) -> dict[str, list[tuple]]:
    checks = {
        "duplicate_users": "SELECT email, COUNT(*) FROM users GROUP BY email HAVING COUNT(*) > 1",
        "duplicate_memberships": "SELECT class_id, user_id, COUNT(*) FROM class_memberships GROUP BY class_id, user_id HAVING COUNT(*) > 1",
        "orphan_memberships": """
            SELECT cm.id FROM class_memberships cm
            LEFT JOIN classrooms c ON c.id = cm.class_id
            LEFT JOIN users u ON u.id = cm.user_id
            WHERE c.id IS NULL OR u.id IS NULL
        """,
        "orphan_assignments": """
            SELECT a.id FROM class_song_assignments a
            LEFT JOIN classrooms c ON c.id = a.class_id
            LEFT JOIN songs s ON s.id = a.song_id
            WHERE c.id IS NULL OR s.id IS NULL
        """,
        "orphan_progress": """
            SELECT p.id FROM song_learning_progress p
            LEFT JOIN users u ON u.id = p.user_id
            LEFT JOIN songs s ON s.id = p.song_id
            WHERE u.id IS NULL OR s.id IS NULL
        """,
        "orphan_sessions": """
            SELECT p.id FROM practice_sessions p
            LEFT JOIN users u ON u.id = p.user_id
            LEFT JOIN songs s ON s.id = p.song_id
            WHERE u.id IS NULL OR s.id IS NULL
        """,
        "orphan_submissions": """
            SELECT s.id FROM assignment_submissions s
            LEFT JOIN users u ON u.id = s.student_id
            LEFT JOIN class_song_assignments a ON a.id = s.assignment_id
            WHERE u.id IS NULL OR a.id IS NULL
        """,
    }
    return {name: list(db.execute(text(query))) for name, query in checks.items()}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true", help="Delete orphan rows after the audit.")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    database = _database_path()
    backup = database.with_name(
        f"{database.stem}.backup-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}{database.suffix}"
    )
    shutil.copy2(database, backup)
    LOGGER.info("Created backup: %s", backup)

    with SessionLocal() as db:
        findings = _audit(db)
        for name, rows in findings.items():
            LOGGER.info("%s: %d candidate rows", name, len(rows))

        if not args.apply:
            LOGGER.info("Dry run complete; no rows deleted.")
            return

        delete_queries = {
            "orphan_submissions": "DELETE FROM assignment_submissions WHERE id IN (SELECT id FROM assignment_submissions s LEFT JOIN users u ON u.id=s.student_id LEFT JOIN class_song_assignments a ON a.id=s.assignment_id WHERE u.id IS NULL OR a.id IS NULL)",
            "orphan_sessions": "DELETE FROM practice_sessions WHERE id IN (SELECT p.id FROM practice_sessions p LEFT JOIN users u ON u.id=p.user_id LEFT JOIN songs s ON s.id=p.song_id WHERE u.id IS NULL OR s.id IS NULL)",
            "orphan_progress": "DELETE FROM song_learning_progress WHERE id IN (SELECT p.id FROM song_learning_progress p LEFT JOIN users u ON u.id=p.user_id LEFT JOIN songs s ON s.id=p.song_id WHERE u.id IS NULL OR s.id IS NULL)",
            "orphan_assignments": "DELETE FROM class_song_assignments WHERE id IN (SELECT a.id FROM class_song_assignments a LEFT JOIN classrooms c ON c.id=a.class_id LEFT JOIN songs s ON s.id=a.song_id WHERE c.id IS NULL OR s.id IS NULL)",
            "orphan_memberships": "DELETE FROM class_memberships WHERE id IN (SELECT cm.id FROM class_memberships cm LEFT JOIN classrooms c ON c.id=cm.class_id LEFT JOIN users u ON u.id=cm.user_id WHERE c.id IS NULL OR u.id IS NULL)",
        }
        for name, query in delete_queries.items():
            deleted = db.execute(text(query)).rowcount
            LOGGER.info("Deleted %d rows from %s", deleted, name)
        db.commit()
        LOGGER.info("Cleanup committed.")


if __name__ == "__main__":
    main()
