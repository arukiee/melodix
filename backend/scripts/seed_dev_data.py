"""Idempotently seed one safe local classroom for development."""

import os
import sys

from sqlalchemy.orm import Session

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.core.database import SessionLocal
from app.core.security import get_password_hash
from app.models.discovery import ClassMembership, Classroom
from app.models.user import User


def seed(db: Session) -> None:
    teacher = db.query(User).filter_by(email="dev-teacher@melodix.local").first()
    if teacher is None:
        teacher = User(
            email="dev-teacher@melodix.local",
            full_name="Dev Teacher",
            password_hash=get_password_hash("dev-teacher"),
            role="TEACHER",
            is_active=True,
            onboarding_completed=True,
        )
        db.add(teacher)
        db.flush()

    classroom = db.query(Classroom).filter_by(name="Dev Piano Class", teacher_id=teacher.id).first()
    if classroom is None:
        classroom = Classroom(
            name="Dev Piano Class",
            description="Local development classroom",
            level="Beginner",
            join_code="DEV12345",
            join_code_enabled=True,
            teacher_id=teacher.id,
        )
        db.add(classroom)
        db.flush()

    for number in range(1, 4):
        student = db.query(User).filter_by(email=f"dev-student{number}@melodix.local").first()
        if student is None:
            student = User(
                email=f"dev-student{number}@melodix.local",
                full_name=f"Dev Student {number}",
                password_hash=get_password_hash("dev-student"),
                role="STUDENT",
                is_active=True,
                onboarding_completed=True,
            )
            db.add(student)
            db.flush()
        membership = db.query(ClassMembership).filter_by(
            class_id=classroom.id, user_id=student.id
        ).first()
        if membership is None:
            db.add(ClassMembership(class_id=classroom.id, user_id=student.id, status="active"))
    db.commit()


if __name__ == "__main__":
    if os.getenv("ENVIRONMENT", "development").lower() not in {"development", "dev", "test"}:
        raise SystemExit("Refusing to seed outside a development environment.")
    with SessionLocal() as session:
        seed(session)
    print("Seeded development classroom: DEV12345")
