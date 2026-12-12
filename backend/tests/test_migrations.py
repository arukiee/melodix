from pathlib import Path
import sqlite3
import subprocess
import sys


def test_classroom_schema_migrates_from_previous_revision(tmp_path, monkeypatch):
    database = tmp_path / "migration.db"
    env = __import__("os").environ.copy()
    env["DATABASE_URL"] = f"sqlite:///{database}"
    backend = Path(__file__).resolve().parents[1]
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "a0d09cad9ea9"],
        cwd=backend,
        env=env,
        check=True,
        capture_output=True,
        text=True,
    )
    with sqlite3.connect(database) as connection:
        connection.execute(
            "INSERT INTO users (id,email,full_name,role,is_active) "
            "VALUES ('teacher-a','teacher-a@example.com','Teacher A','TEACHER',1)"
        )
        connection.execute(
            "INSERT INTO users (id,email,full_name,role,is_active) "
            "VALUES ('student-a','student-a@example.com','Student A','STUDENT',1)"
        )
        connection.execute(
            "INSERT INTO classrooms (id,name,teacher_id,created_at) "
            "VALUES ('class-a','Class A','teacher-a',CURRENT_TIMESTAMP)"
        )
        connection.execute(
            "INSERT INTO class_memberships (id,class_id,user_id,created_at) "
            "VALUES ('membership-a','class-a','student-a',CURRENT_TIMESTAMP)"
        )
        connection.commit()
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=backend,
        env=env,
        check=True,
        capture_output=True,
        text=True,
    )
    assert "e5f6a7b8c9d0" in result.stderr
    with sqlite3.connect(database) as connection:
        classrooms = connection.execute(
            "SELECT join_code, is_archived FROM classrooms ORDER BY id"
        ).fetchall()
        assert len(classrooms) == 1
        assert classrooms[0][0] and classrooms[0][1] == 0
        columns = {row[1] for row in connection.execute("PRAGMA table_info(classrooms)")}
        assert {"is_archived", "archived_at"} <= columns
        indexes = {row[1] for row in connection.execute("PRAGMA index_list(classrooms)")}
        assert "ix_classrooms_is_archived" in indexes
        membership_columns = {row[1] for row in connection.execute("PRAGMA table_info(class_memberships)")}
        assert {"status", "joined_at"} <= membership_columns
        assert len({row[0] for row in classrooms}) == len(classrooms)


def test_course_learning_tables_migrate_from_d4(tmp_path):
    database = tmp_path / "course-migration.db"
    env = __import__("os").environ.copy()
    env["DATABASE_URL"] = f"sqlite:///{database}"
    backend = Path(__file__).resolve().parents[1]
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "d4e5f6a7b8c9"],
        cwd=backend,
        env=env,
        check=True,
        capture_output=True,
        text=True,
    )
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=backend,
        env=env,
        check=True,
        capture_output=True,
        text=True,
    )
    with sqlite3.connect(database) as connection:
        tables = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            )
        }
    assert {"course_attempts", "course_learner_items", "course_confusion_pairs"} <= tables
