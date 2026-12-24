"""Populated upgrade rehearsal. Never accept an external database URL."""
import os
from pathlib import Path
import secrets
import sqlite3
import subprocess
import sys
import time
import uuid

import pytest
import sqlalchemy as sa


@pytest.fixture(params=["sqlite", "postgresql"])
def database(request, tmp_path):
    if request.param == "sqlite":
        yield f"sqlite:///{tmp_path}/source.db", None
        return
    if os.getenv("RUN_PGVECTOR_UPGRADE") != "1":
        pytest.skip("Set RUN_PGVECTOR_UPGRADE=1 with a cached pgvector/pgvector:pg16 image")
    password = secrets.token_hex(24)
    container = subprocess.check_output([
        "docker", "run", "--pull=never", "--rm", "-d", "-p", "127.0.0.1::5432",
        "-e", "POSTGRES_PASSWORD", "pgvector/pgvector:pg16",
    ], env=dict(os.environ, POSTGRES_PASSWORD=password), text=True).strip()
    try:
        port = subprocess.check_output(["docker", "port", container, "5432/tcp"], text=True).strip().split(":")[-1]
        for _ in range(60):
            if subprocess.run(["docker", "exec", container, "pg_isready", "-h", "127.0.0.1", "-U", "postgres"]).returncode == 0:
                break
            time.sleep(.5)
        else:
            pytest.fail("PostgreSQL did not start")
        yield f"postgresql+psycopg2://postgres:{password}@127.0.0.1:{port}/postgres", container
    finally:
        subprocess.run(["docker", "stop", container], check=True)


def restored_copy(url, container, tmp_path, name):
    if not container:
        target = tmp_path / f"{name}.db"
        with sqlite3.connect(url.removeprefix("sqlite:///")) as source, sqlite3.connect(target) as dest:
            source.backup(dest)
        return f"sqlite:///{target}"
    cmd = ["docker", "exec", "-i", container]
    backup = subprocess.check_output(cmd + ["pg_dump", "-U", "postgres", "-Fc", url.rsplit("/", 1)[1]])
    subprocess.run(cmd + ["createdb", "-U", "postgres", name], check=True)
    subprocess.run(cmd + ["pg_restore", "--exit-on-error", "-U", "postgres", "-d", name], input=backup, check=True)
    return url.rsplit("/", 1)[0] + "/" + name


def test_populated_upgrade_recovery(database, tmp_path):
    url, container = database
    ids = {key: str(uuid.uuid4()) for key in "teacher student song room member assignment progress lesson session sub note followup".split()}

    def migrate(revision, direction="upgrade"):
        subprocess.run([sys.executable, "-m", "alembic", direction, revision],
                       cwd=Path(__file__).resolve().parents[1], env=dict(os.environ, DATABASE_URL=url), check=True)

    def run(*statements):
        with sa.create_engine(url).begin() as db:
            for statement in statements:
                db.execute(sa.text(statement), ids)

    def snapshot(source, tables):
        with sa.create_engine(source).connect() as db:
            if not container:
                assert not db.exec_driver_sql("PRAGMA foreign_key_check").all()
            return {table: db.exec_driver_sql(f"SELECT * FROM {table} ORDER BY 1").all() for table in tables}

    def recover(name, tables):
        tables = [*tables, "alembic_version"]
        before = snapshot(url, tables)
        restored = restored_copy(url, container, tmp_path, name)
        assert snapshot(restored, tables) == before
        return restored

    migrate("b7c8d9e0f1a2")
    run("INSERT INTO users(id,email,full_name,role) VALUES (:teacher,'t@example.test','Teacher','TEACHER'),(:student,'s@example.test','Student','STUDENT')",
        "INSERT INTO songs(id,title) VALUES (:song,'Synthetic scale')",
        "INSERT INTO lessons(id,title,slug,teacher_id) VALUES (:lesson,'Scale','scale',:teacher)",
        "INSERT INTO classrooms(id,name,teacher_id) VALUES (:room,'Piano',:teacher)",
        "INSERT INTO class_memberships(id,class_id,user_id) VALUES (:member,:room,:student)",
        "INSERT INTO class_song_assignments(id,class_id,song_id,assigned_by) VALUES (:assignment,:room,:song,:teacher)",
        "INSERT INTO song_learning_progress(id,user_id,song_id,progress_percentage) VALUES (:progress,:student,:song,42)")
    tables = "users songs lessons classrooms class_memberships class_song_assignments song_learning_progress".split()
    url = recover("before_scores", tables)
    migrate("d4e5f6a7b8c9")
    # Legacy sessions can lack a timestamp. Preserve the score without inventing a practice day.
    run("UPDATE classrooms SET join_code='ABC234'",
        "UPDATE song_learning_progress SET phase1_accuracy=87.5",
        "UPDATE class_song_assignments SET title='Play scale',target_phase=1",
        "INSERT INTO practice_sessions(id,user_id,song_id,lesson_id,phase,accuracy,duration_seconds,xp_earned) VALUES (:session,:student,:song,:lesson,1,87.5,10,12)",
        "INSERT INTO assignment_submissions(id,assignment_id,student_id,status,best_accuracy,teacher_grade) VALUES (:sub,:assignment,:student,'graded',87.5,'91')")
    tables += ["practice_sessions", "assignment_submissions"]
    url = recover("before_links", tables)
    migrate("q8d9e0f1a2b3")
    run("UPDATE class_song_assignments SET target_student_id=:student",
        "UPDATE assignment_submissions SET practice_session_id=:session,audio_object_name='assignment-submissions/test/take',audio_content_type='audio/webm',student_question='Which key?',teacher_reply='Middle C'",
        "INSERT INTO practice_note_results(id,practice_session_id,user_id,expected_pitch,played_pitch,result_type,timing_offset_ms,created_at) VALUES (:note,:session,:student,60,60,'correct',17,CURRENT_TIMESTAMP)")
    tables.append("practice_note_results")
    url = recover("before_threads", tables)
    previous = snapshot(url, tables)
    migrate("head")
    assert snapshot(url, tables) == previous
    with sa.create_engine(url).connect() as db:
        assert db.exec_driver_sql("SELECT count(*) FROM practice_days").scalar_one() == 0
        assert [len(previous[t]) for t in tables] == [2] + [1] * (len(tables) - 1)
        joined = db.execute(sa.text("""
            SELECT a.id,c.id,c.teacher_id,a.target_student_id,s.id,s.practice_session_id,p.lesson_id,
                   p.song_id,n.id,n.user_id,g.id,m.id,p.accuracy,s.teacher_grade,s.audio_object_name,
                   g.progress_percentage,g.phase1_accuracy,n.timing_offset_ms
            FROM assignment_submissions s JOIN practice_sessions p ON s.practice_session_id=p.id
            JOIN practice_note_results n ON n.practice_session_id=p.id AND n.user_id=p.user_id
            JOIN class_song_assignments a ON a.id=s.assignment_id AND a.song_id=p.song_id
            JOIN classrooms c ON c.id=a.class_id JOIN class_memberships m ON m.class_id=c.id AND m.user_id=s.student_id
            JOIN song_learning_progress g ON g.user_id=s.student_id AND g.song_id=a.song_id
            WHERE s.student_id=p.user_id AND s.status='graded'
        """)).one()
        assert list(map(str, joined[:12])) == [ids[k] for k in "assignment room teacher student sub session lesson song note student progress member".split()]
        assert tuple(joined[12:]) == (87.5, "91", "assignment-submissions/test/take", 42, 87.5, 17)
        assert db.exec_driver_sql("SELECT join_code FROM classrooms").scalar_one() == "ABC234"
        for table, expected in [("practice_sessions", {"lesson_id", "user_id", "song_id"}),
                                ("assignment_submissions", {"practice_session_id", "student_id", "assignment_id"})]:
            assert expected <= {fk["constrained_columns"][0] for fk in sa.inspect(db).get_foreign_keys(table)}
        assert {(str(author), body) for author, body in db.exec_driver_sql("SELECT author_id,body FROM doubt_messages")} == {
            (ids["teacher"], "Middle C"), (ids["student"], "Which key?")}
        if not container:
            db.exec_driver_sql("PRAGMA foreign_keys=ON")
        with pytest.raises(sa.exc.IntegrityError):
            db.execute(sa.text("UPDATE assignment_submissions SET practice_session_id=:student"), ids)
    run("INSERT INTO doubt_messages(id,doubt_id,author_id,body,created_at) SELECT :followup,id,:student,'Thank you',CURRENT_TIMESTAMP FROM doubts")
    tables += ["doubts", "doubt_messages"]
    restored = recover("recovered", tables)
    migrate("q8d9e0f1a2b3", "downgrade")
    assert not sa.inspect(sa.create_engine(url)).has_table("doubt_messages")
    migrate("head")
    assert len(snapshot(url, tables)["doubt_messages"]) == 2
    recovered = snapshot(restored, tables)
    assert len(recovered["doubt_messages"]) == 3
    assert any(str(row.id) == ids["followup"] and row.body == "Thank you" for row in recovered["doubt_messages"])
