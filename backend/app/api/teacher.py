from hashlib import sha256
import uuid
import secrets
import logging
from datetime import datetime, timezone, timedelta
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Response, status, Query
from minio.error import S3Error
from sqlalchemy.orm import Session
from sqlalchemy import or_, func, select

from app.core.database import get_db
from app.api.course import select_course_path
from app.models.course_learning import CourseAttempt
from app.models.course_lesson import CourseLessonAttempt, CourseLessonProgress
from app.services.student_summary import resolve_offset, skill_mastery, student_summary, weak_notes
from app.api.deps import get_current_active_teacher
from app.models.user import User
from app.models.discovery import (
    Classroom, ClassMembership, ClassSongAssignment, AssignmentSubmission,
    SongLearningProgress,
)
from app.models.song import Song
from app.models.practice_session import PracticeSession
from app.storage.minio_service import minio_service
from app.schemas.teacher import (
    TeacherDashboardResponse,
    StudentSummary,
    StudentDetailResponse,
    ClassroomItem,
    CreateClassRequest,
    UpdateClassRequest,
    JoinCodeToggleRequest,
    AddStudentToClassRequest,
    ClassDetailResponse,
    TeacherAssignmentItem,
    CreateAssignmentPayload,
    UpdateAssignmentPayload,
)
from app.schemas.progress import (
    SubmissionOut, SubmissionGrade,
)

from app.api.doubts import _teacher_doubts
from app.models.discovery import Doubt

router = APIRouter(prefix="/teacher", tags=["teacher"])
logger = logging.getLogger(__name__)


def _generate_join_code(db: Session, length: int = 6) -> str:
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    for _ in range(10):
        code = "".join(secrets.choice(alphabet) for _ in range(length))
        exists = db.query(Classroom).filter(Classroom.join_code == code).first()
        if not exists:
            return code
    return uuid.uuid4().hex[:8].upper()


STATUS_COLORS = {
    "Active": "var(--status-success)",
    "Slowing down": "var(--status-warning)",
    "Inactive": "var(--status-danger)",
    "Not started": "var(--status-neutral, #888)",
}
# Who needs the teacher first: stopped practising, then struggling, then never started, then the rest.
STATUS_ORDER = {"Inactive": 0, "Slowing down": 1, "Not started": 3, "Active": 4}
NOT_ENOUGH_DATA = "Not enough data yet"


def _last_active_text(summary: dict) -> str:
    days = summary["days_since_active"]
    if days is None:
        return "Never"
    if days == 0:
        return "Today"
    if days == 1:
        return "Yesterday"
    return f"{days}d ago" if days < 7 else summary["last_practice_date"].strftime("%b %d")


def _overview(db: Session, student: User) -> dict:
    """Teacher summary with review-due notes for struggling students."""
    profile = student.profile
    summary = student_summary(db, student.id, resolve_offset(None, profile.tz_offset_minutes if profile else None))
    percent = summary["accuracy"]["percent"]
    weak = weak_notes(skill_mastery(db, student.id, datetime.now(timezone.utc)))[:3] if summary["struggling"] else []
    return {
        "summary": summary,
        "last_active": _last_active_text(summary),
        "accuracy": f"{percent}%" if percent is not None else NOT_ENOUGH_DATA,
        "status": summary["status"],
        "statusColor": STATUS_COLORS[summary["status"]],
        "struggling": summary["struggling"],
        "weak_notes": weak,
        "sort_key": (1.5 if summary["struggling"] and summary["status"] == "Active" else STATUS_ORDER[summary["status"]],
                     -(summary["days_since_active"] or 0)),
    }


def _student_item(student: User, row: dict) -> StudentSummary:
    summary = row["summary"]
    return StudentSummary(
        id=str(student.id),
        name=student.full_name or student.email.split("@")[0],
        email=student.email,
        avatar=(student.full_name or student.email)[0].upper(),
        lastActive=row["last_active"],
        lesson=f"{summary['completed_lessons']} lesson{'' if summary['completed_lessons'] == 1 else 's'} done",
        time=f"{summary['practice_minutes_7d']} min",
        accuracy=row["accuracy"],
        status=row["status"],
        statusColor=row["statusColor"],
        struggling=row["struggling"],
        weakNotes=row["weak_notes"],
        accuracyAnswers=summary["accuracy"]["answered"],
        daysSinceActive=summary["days_since_active"],
    )


def _next_course_lesson(db: Session, student_id) -> Optional[dict]:
    """First course lesson the student has neither completed nor placed out of."""
    try:
        lessons = select_course_path(db, student_id).lessons
    except HTTPException:
        return None
    done = {lesson_id for (lesson_id,) in db.query(CourseLessonProgress.lesson_id).filter(
        CourseLessonProgress.user_id == student_id,
        or_(CourseLessonProgress.completed_at.isnot(None), CourseLessonProgress.placed_at.isnot(None)))}
    lesson = next((item for item in lessons if item.id not in done), None)
    return {"slug": lesson.slug, "title": lesson.title} if lesson else None


def _active_member_ids(class_id):
    """Subquery of students still active in a class; teacher endpoints show nothing about anyone else."""
    return select(ClassMembership.user_id).where(ClassMembership.class_id == class_id,
                                                 ClassMembership.status == "active")


def _get_teacher_student_ids(db: Session, teacher_id: uuid.UUID) -> List[uuid.UUID]:
    rows = (
        db.query(ClassMembership.user_id)
        .join(Classroom, Classroom.id == ClassMembership.class_id)
        .filter(Classroom.teacher_id == teacher_id, ClassMembership.status == "active")
        .distinct()
        .all()
    )
    return [r[0] for r in rows]


@router.get("/dashboard", response_model=TeacherDashboardResponse)
def get_teacher_dashboard(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_teacher)
):
    student_ids = _get_teacher_student_ids(db, current_user.id)
    students = db.query(User).filter(User.id.in_(student_ids)).all() if student_ids else []

    rows = sorted(((s, _overview(db, s)) for s in students), key=lambda pair: pair[1]["sort_key"])
    percents = [row["summary"]["accuracy"]["percent"] for _, row in rows if row["summary"]["accuracy"]["percent"] is not None]

    return TeacherDashboardResponse(
        teacher_name=current_user.full_name or "Instructor",
        total_students=len(rows),
        need_review_count=sum(1 for _, row in rows if row["struggling"]),
        # Mean of the students who have enough answers; "--" when none do.
        avg_accuracy=f"{round(sum(percents) / len(percents))}%" if percents else "--",
        open_doubts_count=_teacher_doubts(db, current_user.id).filter(Doubt.status == "open").count(),
        to_grade_count=db.query(AssignmentSubmission).join(
            ClassSongAssignment, ClassSongAssignment.id == AssignmentSubmission.assignment_id).join(
            Classroom, Classroom.id == ClassSongAssignment.class_id).filter(
            Classroom.teacher_id == current_user.id, AssignmentSubmission.status == "submitted",
            AssignmentSubmission.student_id.in_(_active_member_ids(Classroom.id))).count(),
        students=[_student_item(s, row) for s, row in rows],
    )


@router.get("/students", response_model=List[StudentSummary])
def list_teacher_students(
    search: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_teacher)
):
    student_ids = _get_teacher_student_ids(db, current_user.id)
    if not student_ids:
        return []

    query = db.query(User).filter(User.id.in_(student_ids))
    if search:
        query = query.filter(or_(User.full_name.ilike(f"%{search}%"), User.email.ilike(f"%{search}%")))
    rows = sorted(((s, _overview(db, s)) for s in query.all()), key=lambda pair: pair[1]["sort_key"])
    return [_student_item(s, row) for s, row in rows]


@router.get("/students/{student_id}", response_model=StudentDetailResponse)
def get_student_detail(
    student_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_teacher)
):
    student_ids = _get_teacher_student_ids(db, current_user.id)
    if student_id not in student_ids:
        raise HTTPException(status_code=404, detail="Student not found in your classes")

    student = db.query(User).filter(User.id == student_id).first()
    if not student:
        raise HTTPException(status_code=404, detail="Student not found in your classes")

    row = _overview(db, student)
    summary = row["summary"]
    join_str = student.created_at.strftime("%b %Y") if student.created_at else "Recently"

    # Count completed assignments
    completed_assignments = (
        db.query(func.count(AssignmentSubmission.id))
        .join(ClassSongAssignment, ClassSongAssignment.id == AssignmentSubmission.assignment_id)
        .join(Classroom, Classroom.id == ClassSongAssignment.class_id)
        .filter(
            Classroom.teacher_id == current_user.id,
            AssignmentSubmission.student_id == student_id,
            AssignmentSubmission.status.in_(["submitted", "graded"])
        )
        .scalar() or 0
    )

    # This teacher's assignments in classes the student is still in, that the student has not handed in.
    handed_in = db.query(AssignmentSubmission.assignment_id).filter(
        AssignmentSubmission.student_id == student_id, AssignmentSubmission.status.in_(["submitted", "graded"]))
    open_assignments = (
        db.query(ClassSongAssignment, Classroom.name)
        .join(Classroom, Classroom.id == ClassSongAssignment.class_id)
        .join(ClassMembership, ClassMembership.class_id == Classroom.id)
        .filter(Classroom.teacher_id == current_user.id, Classroom.is_archived.is_(False),
                ClassMembership.user_id == student_id, ClassMembership.status == "active",
                or_(ClassSongAssignment.target_student_id.is_(None), ClassSongAssignment.target_student_id == student_id),
                ClassSongAssignment.id.notin_(handed_in))
        .order_by(ClassSongAssignment.due_date.is_(None), ClassSongAssignment.due_date, ClassSongAssignment.created_at)
        .all()
    )

    answers = [(a.created_at, a.target_note, a.played_note, a.correct, a.response_time_ms)
               for a in db.query(CourseLessonAttempt).filter(CourseLessonAttempt.user_id == student_id)
               .order_by(CourseLessonAttempt.created_at.desc()).limit(10)]
    answers += [(a.created_at, a.expected_answer, a.given_answer, a.is_correct, a.response_time_ms)
                for a in db.query(CourseAttempt).filter(CourseAttempt.user_id == student_id)
                .order_by(CourseAttempt.created_at.desc()).limit(10)]
    answers = sorted(answers, key=lambda item: item[0] if item[0].tzinfo else item[0].replace(tzinfo=timezone.utc),
                     reverse=True)[:10]

    return StudentDetailResponse(
        id=str(student.id),
        name=student.full_name or student.email.split("@")[0],
        email=student.email,
        avatar=(student.full_name or student.email)[0].upper(),
        level=f"Level {summary['level']} {summary['level_title']}",
        joinDate=join_str,
        lastActive=row["last_active"],
        stats={
            "practiceTime": f"{summary['total_practice_minutes']} min",
            "accuracy": row["accuracy"],
            "assignmentsCompleted": completed_assignments
        },
        status=row["status"],
        statusColor=row["statusColor"],
        totalXp=summary["total_xp"],
        lessonsCompleted=summary["completed_lessons"],
        lessonsPlaced=summary["placed_lessons"],
        streak=summary["streak"],
        practiceMinutesToday=summary["practice_minutes_today"],
        practiceMinutes7d=summary["practice_minutes_7d"],
        accuracyPercent=summary["accuracy"]["percent"],
        accuracyAnswers=summary["accuracy"]["answered"],
        averageResponseMs=summary["average_response_ms"],
        struggling=row["struggling"],
        weakNotes=row["weak_notes"],
        upcomingAssignments=[{"id": str(a.id), "title": a.title or (a.song.title if a.song else "Song assignment"),
                              "class_name": class_name, "due_date": a.due_date.date().isoformat() if a.due_date else None}
                             for a, class_name in open_assignments],
        nextLesson=_next_course_lesson(db, student_id),
        recentAnswers=[{"created_at": created, "target": target, "played": played, "correct": bool(correct),
                        "response_time_ms": ms} for created, target, played, correct, ms in answers],
    )


@router.get("/classes", response_model=List[ClassroomItem])
def list_classes(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_teacher)
):
    classes = db.query(Classroom).filter(Classroom.teacher_id == current_user.id).order_by(Classroom.created_at.desc()).all()

    items = []
    for c in classes:
        active_members = [m for m in c.memberships if m.status == "active"]
        student_count = len(active_members)
        pending_assignments = len(c.assignments)

        # Calculate average accuracy of active students in this class
        student_ids = [m.user_id for m in active_members]
        if student_ids:
            avg_acc = db.query(func.avg(PracticeSession.accuracy)).filter(
                PracticeSession.user_id.in_(student_ids)
            ).scalar()
            avg_acc_str = f"{int(avg_acc)}%" if avg_acc is not None else "--"

            tot_sec = db.query(func.coalesce(func.sum(PracticeSession.duration_seconds), 0)).filter(
                PracticeSession.user_id.in_(student_ids)
            ).scalar()
            hrs = tot_sec / 3600
            avg_practice_str = f"{hrs:.1f} hrs"
        else:
            avg_acc_str = "--"
            avg_practice_str = "0 hrs"

        items.append(ClassroomItem(
            id=str(c.id),
            name=c.name,
            description=c.description,
            level=c.level or "All Levels",
            join_code=c.join_code,
            join_code_enabled=bool(c.join_code_enabled),
            students=student_count,
            avgAccuracy=avg_acc_str,
            avgPractice=avg_practice_str,
            pendingAssignments=pending_assignments,
            status="Active"
        ))
    return items


@router.post("/classes", response_model=ClassroomItem, status_code=status.HTTP_201_CREATED)
def create_class(
    payload: CreateClassRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_teacher)
):
    join_code = _generate_join_code(db)
    new_class = Classroom(
        name=payload.name.strip(),
        description=payload.description.strip() if payload.description else None,
        level=payload.level or "All Levels",
        join_code=join_code,
        join_code_enabled=True,
        teacher_id=current_user.id
    )
    db.add(new_class)
    db.commit()
    db.refresh(new_class)

    return ClassroomItem(
        id=str(new_class.id),
        name=new_class.name,
        description=new_class.description,
        level=new_class.level,
        join_code=new_class.join_code,
        join_code_enabled=True,
        students=0,
        avgAccuracy="--",
        avgPractice="0 hrs",
        pendingAssignments=0,
        status="Active"
    )


@router.get("/classes/{class_id}", response_model=ClassDetailResponse)
def get_class_detail(
    class_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_teacher)
):
    cls = db.query(Classroom).filter(
        Classroom.id == class_id,
        Classroom.teacher_id == current_user.id,
        Classroom.is_archived.is_(False),
    ).first()
    if not cls:
        raise HTTPException(status_code=404, detail="Classroom not found")

    members = []
    for m in cls.memberships:
        if m.status != "active":
            continue
        u = m.user
        if u:
            row = _overview(db, u)
            members.append({
                "id": str(u.id),
                "name": u.full_name or u.email.split("@")[0],
                "email": u.email,
                "avatar": (u.full_name or u.email)[0].upper(),
                "accuracy": row["accuracy"],
                "lastActive": row["last_active"],
                "status": row["status"],
                "statusColor": row["statusColor"],
                "struggling": row["struggling"],
                "weakNotes": row["weak_notes"],
            })

    assignments = []
    for a in cls.assignments:
        song_title = a.song.title if a.song else "Song Assignment"
        sub_count = len(a.submissions) if a.submissions else 0
        graded_count = sum(1 for s in (a.submissions or []) if s.status == "graded")
        assignments.append({
            "id": str(a.id),
            "title": a.title or song_title,
            "target_phase": a.target_phase or 1,
            "due_date": a.due_date.strftime("%b %d, %Y") if a.due_date else None,
            "created_at": a.created_at.strftime("%b %d, %Y") if a.created_at else "Recent",
            "submissions_count": sub_count,
            "graded_count": graded_count,
        })

    return ClassDetailResponse(
        id=str(cls.id),
        name=cls.name,
        description=cls.description or "",
        level=cls.level or "All Levels",
        join_code=cls.join_code,
        join_code_enabled=bool(cls.join_code_enabled),
        students=len(members),
        schedule="Self-paced",
        members=members,
        assignments=assignments
    )


@router.patch("/classes/{class_id}", response_model=ClassroomItem)
def update_class(
    class_id: uuid.UUID,
    payload: UpdateClassRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_teacher)
):
    cls = db.query(Classroom).filter(Classroom.id == class_id, Classroom.teacher_id == current_user.id).first()
    if not cls:
        raise HTTPException(status_code=404, detail="Classroom not found")

    if payload.name is not None and payload.name.strip():
        cls.name = payload.name.strip()
    if payload.description is not None:
        cls.description = payload.description.strip() or None
    if payload.level is not None:
        cls.level = payload.level.strip() or None

    db.commit()
    db.refresh(cls)

    return ClassroomItem(
        id=str(cls.id),
        name=cls.name,
        description=cls.description,
        level=cls.level or "All Levels",
        join_code=cls.join_code,
        join_code_enabled=bool(cls.join_code_enabled),
        students=len([m for m in cls.memberships if m.status == "active"]),
        avgAccuracy="--",
        avgPractice="0 hrs",
        pendingAssignments=len(cls.assignments),
        status="Active"
    )


@router.delete("/classes/{class_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_class(
    class_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_teacher)
):
    cls = db.query(Classroom).filter(Classroom.id == class_id, Classroom.teacher_id == current_user.id).first()
    if not cls:
        raise HTTPException(status_code=404, detail="Classroom not found")

    cls.is_archived = True
    cls.archived_at = datetime.now(timezone.utc)
    cls.join_code_enabled = False
    db.commit()
    return None


@router.post("/classes/{class_id}/regenerate-code")
def regenerate_join_code(
    class_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_teacher)
):
    cls = db.query(Classroom).filter(
        Classroom.id == class_id,
        Classroom.teacher_id == current_user.id,
        Classroom.is_archived.is_(False),
    ).first()
    if not cls:
        raise HTTPException(status_code=404, detail="Classroom not found")

    new_code = _generate_join_code(db)
    cls.join_code = new_code
    db.commit()
    return {"ok": True, "join_code": new_code}


@router.patch("/classes/{class_id}/join-code")
def toggle_join_code(
    class_id: uuid.UUID,
    payload: JoinCodeToggleRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_teacher)
):
    cls = db.query(Classroom).filter(
        Classroom.id == class_id,
        Classroom.teacher_id == current_user.id,
        Classroom.is_archived.is_(False),
    ).first()
    if not cls:
        raise HTTPException(status_code=404, detail="Classroom not found")

    cls.join_code_enabled = payload.enabled
    db.commit()
    return {"ok": True, "join_code_enabled": cls.join_code_enabled}


@router.post("/classes/{class_id}/students")
def add_student_to_class(
    class_id: uuid.UUID,
    payload: AddStudentToClassRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_teacher)
):
    cls = db.query(Classroom).filter(
        Classroom.id == class_id,
        Classroom.teacher_id == current_user.id,
        Classroom.is_archived.is_(False),
    ).first()
    if not cls:
        raise HTTPException(status_code=404, detail="Classroom not found")

    student = None
    if payload.student_id:
        student = db.query(User).filter(User.id == uuid.UUID(payload.student_id)).first()
    elif payload.email_or_username:
        query_val = payload.email_or_username.strip()
        student = db.query(User).filter(
            or_(User.email.ilike(query_val), User.full_name.ilike(query_val))
        ).first()

    if not student:
        raise HTTPException(status_code=404, detail="Student not found")

    existing = db.query(ClassMembership).filter(
        ClassMembership.class_id == class_id,
        ClassMembership.user_id == student.id
    ).first()

    if existing:
        if existing.status != "active":
            existing.status = "active"
            existing.joined_at = datetime.now(timezone.utc)
            db.commit()
    else:
        membership = ClassMembership(class_id=class_id, user_id=student.id, status="active")
        db.add(membership)
        db.commit()

        # Also auto-create not-started submissions for existing class assignments.
        for a in cls.assignments:
            if a.target_student_id not in (None, student.id):
                continue
            sub = db.query(AssignmentSubmission).filter(
                AssignmentSubmission.assignment_id == a.id,
                AssignmentSubmission.student_id == student.id
            ).first()
            if not sub:
                db.add(AssignmentSubmission(assignment_id=a.id, student_id=student.id, status="not_started"))
        db.commit()

    return {"ok": True, "class_id": str(class_id), "student_id": str(student.id)}


@router.delete("/classes/{class_id}/students/{student_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_student_from_class(
    class_id: uuid.UUID,
    student_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_teacher)
):
    cls = db.query(Classroom).filter(Classroom.id == class_id, Classroom.teacher_id == current_user.id).first()
    if not cls:
        raise HTTPException(status_code=404, detail="Classroom not found")

    membership = db.query(ClassMembership).filter(
        ClassMembership.class_id == class_id,
        ClassMembership.user_id == student_id
    ).first()

    if not membership:
        raise HTTPException(status_code=404, detail="Student is not enrolled in this class")

    membership.status = "removed"
    db.commit()
    return None


@router.get("/assignments", response_model=List[TeacherAssignmentItem])
def list_assignments(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_teacher)
):
    class_assignments = (
        db.query(ClassSongAssignment)
        .join(Classroom, Classroom.id == ClassSongAssignment.class_id)
        .filter(Classroom.teacher_id == current_user.id)
        .order_by(ClassSongAssignment.created_at.desc())
        .all()
    )

    items = []
    for ca in class_assignments:
        song_title = ca.song.title if ca.song else "Song Practice"
        display_title = ca.title or song_title
        sub_count = len(ca.submissions) if ca.submissions else 0
        graded_count = sum(1 for s in (ca.submissions or []) if s.status == "graded")
        items.append(TeacherAssignmentItem(
            id=str(ca.id),
            title=display_title,
            description=ca.instructions or f"Assigned to {ca.classroom.name}",
            category="Song",
            difficulty="INTERMEDIATE",
            estimated_duration=25,
            class_name=ca.classroom.name,
            class_id=str(ca.class_id),
            song_id=str(ca.song_id),
            target_phase=ca.target_phase or 1,
            target_accuracy=ca.target_accuracy,
            due_date=ca.due_date.isoformat() if ca.due_date else None,
            created_at=ca.created_at.strftime("%b %d, %Y") if ca.created_at else "Recently",
            status="Active",
            submissions_count=sub_count,
            graded_count=graded_count,
        ))

    return items


@router.post("/assignments", response_model=TeacherAssignmentItem, status_code=status.HTTP_201_CREATED)
def create_assignment(
    payload: CreateAssignmentPayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_teacher)
):
    cid = uuid.UUID(payload.target_class_id)
    cls = db.query(Classroom).filter(Classroom.id == cid, Classroom.teacher_id == current_user.id).first()
    if not cls:
        raise HTTPException(status_code=404, detail="Classroom not found")

    sid = uuid.UUID(payload.song_id)
    song = db.query(Song).filter(Song.id == sid).first()
    if not song:
        raise HTTPException(status_code=404, detail="Song not found")

    parsed_due_date = None
    if payload.due_date:
        try:
            parsed_due_date = datetime.fromisoformat(payload.due_date.replace("Z", "+00:00"))
        except Exception:
            parsed_due_date = None

    if not song.is_public:
        raise HTTPException(status_code=404, detail="Choose a public library song")
    if payload.target_student_id and not db.query(ClassMembership).filter_by(
        class_id=cid, user_id=payload.target_student_id, status="active"
    ).first():
        raise HTTPException(status_code=404, detail="Student not in this classroom")

    ca = ClassSongAssignment(
        class_id=cid,
        target_student_id=payload.target_student_id,
        song_id=sid,
        assigned_by=current_user.id,
        title=payload.title.strip() if payload.title else song.title,
        instructions=payload.instructions.strip() if payload.instructions else None,
        target_phase=payload.target_phase or 1,
        target_accuracy=payload.target_accuracy,
        due_date=parsed_due_date,
    )
    db.add(ca)
    db.flush()

    # Auto-create pending submissions for active members
    active_members = db.query(ClassMembership).filter(
        ClassMembership.class_id == cid,
        ClassMembership.status == "active"
    ).all()
    if ca.target_student_id:
        active_members = [m for m in active_members if m.user_id == ca.target_student_id]
    for m in active_members:
        db.add(AssignmentSubmission(assignment_id=ca.id, student_id=m.user_id, status="not_started"))

    db.commit()
    db.refresh(ca)

    return TeacherAssignmentItem(
        id=str(ca.id),
        title=ca.title or song.title,
        description=ca.instructions or f"Assigned to {cls.name}",
        category="Song",
        difficulty="INTERMEDIATE",
        estimated_duration=25,
        class_name=cls.name,
        class_id=str(cls.id),
        song_id=str(song.id),
        target_phase=ca.target_phase or 1,
        target_accuracy=ca.target_accuracy,
        due_date=ca.due_date.isoformat() if ca.due_date else None,
        created_at=ca.created_at.strftime("%b %d, %Y"),
        status="Active",
        submissions_count=len(active_members),
        graded_count=0
    )


@router.patch("/assignments/{assignment_id}", response_model=TeacherAssignmentItem)
def update_assignment(
    assignment_id: uuid.UUID,
    payload: UpdateAssignmentPayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_teacher)
):
    ca = (
        db.query(ClassSongAssignment)
        .join(Classroom, Classroom.id == ClassSongAssignment.class_id)
        .filter(ClassSongAssignment.id == assignment_id, Classroom.teacher_id == current_user.id)
        .first()
    )
    if not ca:
        raise HTTPException(status_code=404, detail="Assignment not found")

    if payload.title is not None and payload.title.strip():
        ca.title = payload.title.strip()
    if payload.instructions is not None:
        ca.instructions = payload.instructions.strip() or None
    if payload.target_phase is not None:
        ca.target_phase = payload.target_phase
    if payload.target_accuracy is not None:
        ca.target_accuracy = payload.target_accuracy
    if payload.due_date is not None:
        try:
            ca.due_date = datetime.fromisoformat(payload.due_date.replace("Z", "+00:00")) if payload.due_date else None
        except Exception:
            pass

    db.commit()
    db.refresh(ca)

    sub_count = len(ca.submissions) if ca.submissions else 0
    graded_count = sum(1 for s in (ca.submissions or []) if s.status == "graded")

    return TeacherAssignmentItem(
        id=str(ca.id),
        title=ca.title or (ca.song.title if ca.song else "Assignment"),
        description=ca.instructions or f"Assigned to {ca.classroom.name}",
        category="Song",
        difficulty="INTERMEDIATE",
        estimated_duration=25,
        class_name=ca.classroom.name,
        class_id=str(ca.class_id),
        song_id=str(ca.song_id),
        target_phase=ca.target_phase or 1,
        target_accuracy=ca.target_accuracy,
        due_date=ca.due_date.isoformat() if ca.due_date else None,
        created_at=ca.created_at.strftime("%b %d, %Y"),
        status="Active",
        submissions_count=sub_count,
        graded_count=graded_count,
    )


@router.delete("/assignments/{assignment_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_assignment(
    assignment_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_teacher)
):
    ca = (
        db.query(ClassSongAssignment)
        .join(Classroom, Classroom.id == ClassSongAssignment.class_id)
        .filter(ClassSongAssignment.id == assignment_id, Classroom.teacher_id == current_user.id)
        .first()
    )
    if not ca:
        raise HTTPException(status_code=404, detail="Assignment not found")

    audio_objects = [submission.audio_object_name for submission in ca.submissions if submission.audio_object_name]
    db.delete(ca)
    db.commit()
    if minio_service:
        for object_name in audio_objects:
            try:
                minio_service.delete(object_name)
            except Exception as exc:
                logger.warning("Could not remove assignment recording %s: %s", object_name, exc)
    return None


def _submission_out(db: Session, s: AssignmentSubmission) -> SubmissionOut:
    from app.api.practice import session_review_facts
    from app.services.ai_coach.coaching_service import song_feedback
    return SubmissionOut(
        id=str(s.id),
        assignment_id=str(s.assignment_id),
        student_id=str(s.student_id),
        student_name=s.student.full_name or s.student.email.split("@")[0] if s.student else "Unknown",
        status=s.status or "not_started",
        best_accuracy=s.best_accuracy,
        best_phase=s.best_phase,
        student_question=s.student_question, teacher_reply=s.teacher_reply,
        teacher_grade=s.teacher_grade,
        teacher_feedback=s.teacher_feedback,
        has_audio=bool(s.audio_object_name),
        submitted_at=s.submitted_at,
        graded_at=s.graded_at,
        # The coach's review of the submitted run, so the teacher sees what went wrong before listening.
        coach_review=song_feedback(session_review_facts(db, s.practice_session_id)) if s.practice_session_id else None,
    )


@router.get("/assignments/{assignment_id}/submissions", response_model=List[SubmissionOut])
def list_submissions(
    assignment_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_teacher),
):
    assignment = (
        db.query(ClassSongAssignment)
        .join(Classroom, Classroom.id == ClassSongAssignment.class_id)
        .filter(ClassSongAssignment.id == assignment_id, Classroom.teacher_id == current_user.id)
        .first()
    )
    if not assignment:
        raise HTTPException(status_code=404, detail="Assignment not found")

    subs = db.query(AssignmentSubmission).filter(
        AssignmentSubmission.assignment_id == assignment_id,
        AssignmentSubmission.student_id.in_(_active_member_ids(assignment.class_id)),
    ).all()

    return [_submission_out(db, s) for s in subs]


@router.get("/submissions/{submission_id}/audio")
def get_submission_audio(
    submission_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_teacher),
):
    sub = (
        db.query(AssignmentSubmission)
        .join(ClassSongAssignment, ClassSongAssignment.id == AssignmentSubmission.assignment_id)
        .join(Classroom, Classroom.id == ClassSongAssignment.class_id)
        .filter(AssignmentSubmission.id == submission_id, Classroom.teacher_id == current_user.id,
                AssignmentSubmission.student_id.in_(_active_member_ids(Classroom.id)))
        .first()
    )
    if not sub or not sub.audio_object_name:
        raise HTTPException(status_code=404, detail="Recording not found")
    if minio_service is None:
        raise HTTPException(status_code=503, detail="Audio storage is unavailable")
    try:
        audio_bytes = minio_service.download(sub.audio_object_name)
    except Exception as exc:
        if isinstance(exc, FileNotFoundError) or (isinstance(exc, S3Error) and exc.code == "NoSuchKey"):
            raise HTTPException(status_code=404, detail="Recording not found") from exc
        raise HTTPException(status_code=503, detail="Audio storage is unavailable") from exc
    if sub.audio_sha256 and sha256(audio_bytes).hexdigest() != sub.audio_sha256:
        raise HTTPException(status_code=503, detail="Recording integrity check failed.")
    return Response(
        content=audio_bytes,
        media_type=sub.audio_content_type or "audio/webm",
        headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"},
    )


@router.patch("/submissions/{submission_id}", response_model=SubmissionOut)
def grade_submission(
    submission_id: uuid.UUID,
    payload: SubmissionGrade,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_teacher),
):
    sub = (
        db.query(AssignmentSubmission)
        .join(ClassSongAssignment, ClassSongAssignment.id == AssignmentSubmission.assignment_id)
        .join(Classroom, Classroom.id == ClassSongAssignment.class_id)
        .filter(AssignmentSubmission.id == submission_id, Classroom.teacher_id == current_user.id,
                AssignmentSubmission.student_id.in_(_active_member_ids(Classroom.id)))
        .first()
    )
    if not sub:
        raise HTTPException(status_code=404, detail="Submission not found")

    grading = payload.teacher_grade is not None or payload.teacher_feedback is not None
    if grading and sub.status not in ("submitted", "graded"):
        raise HTTPException(status_code=409, detail="No submitted performance to grade")
    if payload.teacher_reply is not None:
        if not sub.student_question:
            raise HTTPException(status_code=409, detail="No question to answer")
        sub.teacher_reply = payload.teacher_reply.strip()
    if payload.teacher_grade is not None:
        sub.teacher_grade = payload.teacher_grade
    if payload.teacher_feedback is not None:
        sub.teacher_feedback = payload.teacher_feedback
    if grading:
        sub.status = "graded"
        sub.graded_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(sub)

    return _submission_out(db, sub)
