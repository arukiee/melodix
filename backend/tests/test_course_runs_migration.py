import sqlite3

from tests.test_practice_days import _alembic


def test_course_runs_migration_keeps_old_rows_null_and_downgrades(tmp_path):
    database = tmp_path / "runs.db"
    _alembic(database, "upgrade", "k2d3e4f5a6b7")
    with sqlite3.connect(database) as conn:
        conn.execute("INSERT INTO course_lesson_attempts (id,user_id,lesson_id,step,target_note,played_note,correct,created_at) "
                     "VALUES ('a1','s1','l1','find','C4','D4',0,'2026-12-10 10:00:00')")
        conn.execute("INSERT INTO course_attempts (id,user_id,lesson_id,exercise_id,item_key,exercise_type,input_source,"
                     "expected_answer,is_correct,response_time_ms,hints_used,replays_used) VALUES "
                     "('c1','s1','l1','e1','C','note','on_screen','C',1,0,0,0),"
                     "('c2','s1','l1','e1','C','note','on_screen','C',1,1500,0,0)")
        conn.commit()

    _alembic(database, "upgrade", "l3e4f5a6b7c8")
    with sqlite3.connect(database) as conn:
        assert conn.execute("SELECT response_time_ms FROM course_lesson_attempts").fetchone() == (None,)
        # The old placeholder 0 becomes "not recorded"; a real measurement is kept.
        assert conn.execute("SELECT id, response_time_ms FROM course_attempts ORDER BY id").fetchall() == [("c1", None), ("c2", 1500)]
        assert conn.execute("SELECT COUNT(*) FROM course_lesson_runs").fetchone() == (0,)

    _alembic(database, "downgrade", "k2d3e4f5a6b7")
    with sqlite3.connect(database) as conn:
        assert "response_time_ms" not in {row[1] for row in conn.execute("PRAGMA table_info(course_lesson_attempts)")}
        assert not conn.execute("SELECT name FROM sqlite_master WHERE name='course_lesson_runs'").fetchall()
        assert conn.execute("SELECT COUNT(*) FROM course_lesson_attempts").fetchone() == (1,)
