"""Seed script for Melodix virtual classroom demo.
Creates:
- 1 Teacher (teacher@melodix.app)
- 6 Students (student1..6@melodix.app)
- 2 Classrooms ("Beginner Piano Batch A", "Intermediate Classical Studio") with unique join codes
- Enrolls students into classrooms
- Seeds 3 ClassSongAssignments
- Seeds student submissions with progress and grades
- Compatible with SQLite and PostgreSQL.
"""
import uuid
from datetime import datetime, timezone, timedelta
from app.core.database import SessionLocal, engine, Base
from app.core.security import get_password_hash
from app.models.user import User
from app.models.song import Song
from app.models.discovery import Classroom, ClassMembership, ClassSongAssignment, AssignmentSubmission
from app.models.practice_session import PracticeSession

def seed_demo_data():
    db = SessionLocal()
    try:
        print("🌱 Seeding Melodix Classroom Demo Data...")

        # 1. Ensure or create Teacher
        teacher = db.query(User).filter(User.email == "teacher@melodix.app").first()
        if not teacher:
            teacher = User(
                email="teacher@melodix.app",
                password_hash=get_password_hash("teacher123"),
                full_name="Prof. Clara Schumann",
                role="TEACHER",
                is_active=True,
                onboarding_completed=True
            )
            db.add(teacher)
            db.flush()
            print(f"  ✓ Created teacher: {teacher.email}")
        else:
            teacher.role = "TEACHER"
            db.flush()

        # 2. Ensure or create 6 Students
        students = []
        student_names = [
            ("Alice Walker", "student1@melodix.app"),
            ("Bob Dylan", "student2@melodix.app"),
            ("Charlie Parker", "student3@melodix.app"),
            ("Diana Ross", "student4@melodix.app"),
            ("Evan Evans", "student5@melodix.app"),
            ("Fiona Apple", "student6@melodix.app"),
        ]

        for full_name, email in student_names:
            st = db.query(User).filter(User.email == email).first()
            if not st:
                st = User(
                    email=email,
                    password_hash=get_password_hash("student123"),
                    full_name=full_name,
                    role="STUDENT",
                    is_active=True,
                    onboarding_completed=True
                )
                db.add(st)
                db.flush()
                print(f"  ✓ Created student: {email}")
            students.append(st)

        # 3. Ensure a Song exists
        song = db.query(Song).first()
        if not song:
            song = Song(
                title="Clair de Lune",
                artist="Claude Debussy",
                difficulty="INTERMEDIATE",
                bpm=66,
                is_published=True
            )
            db.add(song)
            db.flush()
            print("  ✓ Created demo song: Clair de Lune")

        song2 = db.query(Song).filter(Song.id != song.id).first()
        if not song2:
            song2 = Song(
                title="Für Elise",
                artist="Ludwig van Beethoven",
                difficulty="BEGINNER",
                bpm=120,
                is_published=True
            )
            db.add(song2)
            db.flush()
            print("  ✓ Created demo song: Für Elise")

        # 4. Create 2 Classrooms
        class1 = db.query(Classroom).filter(Classroom.name == "Beginner Piano Batch A", Classroom.teacher_id == teacher.id).first()
        if not class1:
            class1 = Classroom(
                name="Beginner Piano Batch A",
                description="Introductory classical and pop repertoire with focus on single-hand accuracy.",
                level="Beginner",
                join_code="BEG101",
                join_code_enabled=True,
                teacher_id=teacher.id
            )
            db.add(class1)
            db.flush()
            print(f"  ✓ Created classroom: {class1.name} (Code: {class1.join_code})")
        else:
            class1.join_code = "BEG101"
            class1.join_code_enabled = True

        class2 = db.query(Classroom).filter(Classroom.name == "Intermediate Classical Studio", Classroom.teacher_id == teacher.id).first()
        if not class2:
            class2 = Classroom(
                name="Intermediate Classical Studio",
                description="Two-hand independence, tempo discipline, and expressive dynamics.",
                level="Intermediate",
                join_code="INT202",
                join_code_enabled=True,
                teacher_id=teacher.id
            )
            db.add(class2)
            db.flush()
            print(f"  ✓ Created classroom: {class2.name} (Code: {class2.join_code})")
        else:
            class2.join_code = "INT202"
            class2.join_code_enabled = True

        # 5. Enroll students into classes
        # Class 1: students 0, 1, 2, 3
        for st in students[:4]:
            mem = db.query(ClassMembership).filter(ClassMembership.class_id == class1.id, ClassMembership.user_id == st.id).first()
            if not mem:
                db.add(ClassMembership(class_id=class1.id, user_id=st.id, status="active"))

        # Class 2: students 2, 3, 4, 5 (overlap)
        for st in students[2:]:
            mem = db.query(ClassMembership).filter(ClassMembership.class_id == class2.id, ClassMembership.user_id == st.id).first()
            if not mem:
                db.add(ClassMembership(class_id=class2.id, user_id=st.id, status="active"))

        db.flush()

        # 6. Create Assignments
        # Assignment 1: Für Elise for Beginner Class
        a1 = db.query(ClassSongAssignment).filter(ClassSongAssignment.class_id == class1.id, ClassSongAssignment.song_id == song2.id).first()
        if not a1:
            a1 = ClassSongAssignment(
                class_id=class1.id,
                song_id=song2.id,
                assigned_by=teacher.id,
                title="Für Elise - Main Theme Practice",
                instructions="Focus on clean right-hand legato notes in Phase 1 before attempting chords.",
                target_phase=1,
                target_accuracy=85.0,
                due_date=datetime.now(timezone.utc) + timedelta(days=5)
            )
            db.add(a1)
            db.flush()

        # Assignment 2: Clair de Lune for Intermediate Class
        a2 = db.query(ClassSongAssignment).filter(ClassSongAssignment.class_id == class2.id, ClassSongAssignment.song_id == song.id).first()
        if not a2:
            a2 = ClassSongAssignment(
                class_id=class2.id,
                song_id=song.id,
                assigned_by=teacher.id,
                title="Clair de Lune - Phase 2 Chord Voicings",
                instructions="Practice left-hand arpeggios while keeping steady tempo at 60 BPM.",
                target_phase=2,
                target_accuracy=90.0,
                due_date=datetime.now(timezone.utc) + timedelta(days=7)
            )
            db.add(a2)
            db.flush()

        # 7. Create Submissions & Practice History
        # Student 0 submitted Für Elise
        sub0 = db.query(AssignmentSubmission).filter(AssignmentSubmission.assignment_id == a1.id, AssignmentSubmission.student_id == students[0].id).first()
        if not sub0:
            sub0 = AssignmentSubmission(
                assignment_id=a1.id,
                student_id=students[0].id,
                status="submitted",
                best_accuracy=92.5,
                best_phase=1,
                submitted_at=datetime.now(timezone.utc) - timedelta(hours=3)
            )
            db.add(sub0)

        # Student 1 has graded submission on Für Elise
        sub1 = db.query(AssignmentSubmission).filter(AssignmentSubmission.assignment_id == a1.id, AssignmentSubmission.student_id == students[1].id).first()
        if not sub1:
            sub1 = AssignmentSubmission(
                assignment_id=a1.id,
                student_id=students[1].id,
                status="graded",
                best_accuracy=96.0,
                best_phase=1,
                teacher_grade="A",
                teacher_feedback="Superb phrasing and rhythmic accuracy!",
                submitted_at=datetime.now(timezone.utc) - timedelta(days=1),
                graded_at=datetime.now(timezone.utc) - timedelta(hours=12)
            )
            db.add(sub1)

        # Student 2 and 3 have pending submissions
        for st in students[2:4]:
            sub = db.query(AssignmentSubmission).filter(AssignmentSubmission.assignment_id == a1.id, AssignmentSubmission.student_id == st.id).first()
            if not sub:
                db.add(AssignmentSubmission(
                    assignment_id=a1.id,
                    student_id=st.id,
                    status="pending"
                ))

        # Practice Sessions for students so stats are populated
        for i, st in enumerate(students):
            existing_sess = db.query(PracticeSession).filter(PracticeSession.user_id == st.id).first()
            if not existing_sess:
                sess = PracticeSession(
                    user_id=st.id,
                    song_id=song.id,
                    phase=1,
                    accuracy=88.0 + (i * 2),
                    duration_seconds=900 + (i * 300),
                    xp_earned=250 + (i * 50)
                )
                db.add(sess)

        db.commit()
        print("✅ Demo seeding complete! Ready for evaluation.")
    except Exception as e:
        db.rollback()
        print(f"❌ Error seeding demo: {e}")
        raise
    finally:
        db.close()

if __name__ == "__main__":
    seed_demo_data()
