"""Reset the local SQLite development database and seed the Ear-First course."""

import argparse
import os
import subprocess
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
os.chdir(BACKEND_DIR)
sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy.engine import make_url

from app.core.config import settings


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--confirm", action="store_true", help="confirm deletion of the development database")
    args = parser.parse_args()
    if not args.confirm:
        parser.error("pass --confirm to reset the development database")
    if settings.ENVIRONMENT != "development":
        parser.error("ENVIRONMENT must be development")

    url = make_url(settings.DATABASE_URL)
    if url.get_backend_name() != "sqlite" or not url.database or url.database == ":memory:":
        parser.error("reset_dev_db.py only resets a file-backed SQLite database")
    database_path = Path(url.database)
    if not database_path.is_absolute():
        database_path = BACKEND_DIR / database_path
    database_path = database_path.resolve()
    if not database_path.is_relative_to(BACKEND_DIR):
        parser.error("the development database must be inside the backend directory")

    database_path.unlink(missing_ok=True)
    Path(f"{database_path}-wal").unlink(missing_ok=True)
    Path(f"{database_path}-shm").unlink(missing_ok=True)
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=BACKEND_DIR, check=True)

    from app.core.database import SessionLocal
    from app.db.seed_ear_course import seed_ear_course

    with SessionLocal() as db:
        seed_ear_course(db)
    print("Reset development database and seeded Ear-First Units 1 and 2.")


if __name__ == "__main__":
    main()
