"""Store the Unit 1 pilot so its answers can reference real lesson and exercise rows. Safe to rerun."""

from app.core.database import SessionLocal
from app.db.course_pilot import pilot_path


def seed_course_pilot(db):
    # merge() upserts by primary key down the cascade; the ids are fixed uuid5 values from course_pilot.py.
    db.merge(pilot_path())
    db.commit()


if __name__ == "__main__":
    with SessionLocal() as session:
        seed_course_pilot(session)
    print("Seeded the Unit 1 pilot: 1 lesson, 12 exercises (unpublished).")
