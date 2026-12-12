import uuid
import secrets
import logging
from datetime import datetime, timezone, timedelta
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Response, status, Query
from sqlalchemy.orm import Session
from sqlalchemy import or_, func

from app.core.database import get_db
from app.core.mastery_config import NEED_REVIEW_ACCURACY_BELOW, FALLING_BEHIND_INACTIVE_DAYS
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


def _get_student_stats(db: Session, student_id: uuid.UUID):
    """Compute student stats from PracticeSession table."""
    total_seconds = db.query(func.coalesce(func.sum(PracticeSession.duration_seconds), 0)).filter(
        PracticeSession.user_id == student_id
    ).scalar()
    hours = total_seconds / 3600
    practice_time = f"{hours:.1f} hrs"

    avg_acc = db.query(func.avg(PracticeSession.accuracy)).filter(
        PracticeSession.user_id == student_id
    ).scalar()
    accuracy = int(avg_acc) if avg_acc is not None else 0

    latest = (
        db.query(PracticeSession)
        .filter(PracticeSession.user_id == student_id)
        .order_by(PracticeSession.created_at.desc())
        .first()
    )
    last_song = "No sessions yet"
    last_active_str = "Never"
    if latest:
        if latest.song:
            last_song = latest.song.title
        created = latest.created_at if latest.created_at.tzinfo else latest.created_at.replace(tzinfo=timezone.utc)
        diff = datetime.now(timezone.utc) - created
        if diff.days == 0:
            last_active_str = "Today"
        elif diff.days == 1:
            last_active_str = "Yesterday"
        elif diff.days < 7:
            last_active_str = f"{diff.days}d ago"
        else:
            last_active_str = latest.created_at.strftime("%b %d")

    status_str = "On Track"
    status_color = "var(--status-success)"
    if not latest:
        status_str = "Not Started"
        status_color = "var(--status-neutral, #888)"
    elif accuracy < NEED_REVIEW_ACCURACY_BELOW:
        status_str = "Needs Review"
        status_color = "var(--status-warning)"
    else:
        created = latest.created_at if latest.created_at.tzinfo else latest.created_at.replace(tzinfo=timezone.utc)
        if created < datetime.now(timezone.utc) - timedelta(days=FALLING_BEHIND_INACTIVE_DAYS):
            status_str = "Falling Behind"
            status_color = "var(--status-danger)"

    return {
        "practice_time": practice_time,
        "accuracy": f"{accuracy}%",
        "accuracy_num": accuracy,
        "lesson": last_song,
        "last_active": last_active_str,
        "status": status_str,
        "statusColor": status_color
    }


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

    student_summaries = []
    accuracies = []
    need_review = 0

    for s in students:
        stats = _get_student_stats(db, s.id)
        accuracies.append(stats["accuracy_num"])
        if stats["status"] == "Needs Review":
            need_review += 1

        student_summaries.append(StudentSummary(
            id=str(s.id),
            name=s.full_name or s.email.split("@")[0],
            email=s.email,
            avatar=(s.full_name or s.email)[0].upper(),
            lastActive=stats["last_active"],
            lesson=stats["lesson"],
            time=stats["practice_time"],
            accuracy=stats["accuracy"],
            status=stats["status"],
            statusColor=stats["statusColor"]
        ))

    avg_acc = int(sum(accuracies) / len(accuracies)) if accuracies else 0

    return TeacherDashboardResponse(
        teacher_name=current_user.full_name or "Instructor",
        total_students=len(student_summaries),
        need_review_count=need_review,
        avg_accuracy=f"{avg_acc}%" if accuracies else "--",
        students=student_summaries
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
    students = query.all()

    result = []
    for s in students:
        stats = _get_student_stats(db, s.id)
        result.append(StudentSummary(
            id=str(s.id),
            name=s.full_name or s.email.split("@")[0],
            email=s.email,
            avatar=(s.full_name or s.email)[0].upper(),
            lastActive=stats["last_active"],
            lesson=stats["lesson"],
            time=stats["practice_time"],
            accuracy=stats["accuracy"],
            status=stats["status"],
            statusColor=stats["statusColor"]
        ))
    return result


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
        raise HTTPException(status_code=404, detail="Student not found")

    stats = _get_student_stats(db, student.id)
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

    return StudentDetailResponse(
        id=str(student.id),
        name=student.full_name or student.email.split("@")[0],
        email=student.email,
        avatar=(student.full_name or student.email)[0].upper(),
        level="Intermediate",
        joinDate=join_str,
        lastActive=stats["last_active"],
        stats={
            "practiceTime": stats["practice_time"],
            "accuracy": stats["accuracy"],
            "assignmentsCompleted": completed_assignments
        }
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
            stats = _get_student_stats(db, u.id)
            members.append({
                "id": str(u.id),
                "name": u.full_name or u.email.split("@")[0],
                "email": u.email,
                "avatar": (u.full_name or u.email)[0].upper(),
                "accuracy": stats["accuracy"],
                "lastActive": stats["last_active"],
                "status": stats["status"]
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

    ca = ClassSongAssignment(
        class_id=cid,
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
        AssignmentSubmission.assignment_id == assignment_id
    ).all()

    return [
        SubmissionOut(
            id=str(s.id),
            assignment_id=str(s.assignment_id),
            student_id=str(s.student_id),
            student_name=s.student.full_name or s.student.email.split("@")[0] if s.student else "Unknown",
            status=s.status or "not_started",
            best_accuracy=s.best_accuracy,
            best_phase=s.best_phase,
            teacher_grade=s.teacher_grade,
            teacher_feedback=s.teacher_feedback,
            has_audio=bool(s.audio_object_name),
            submitted_at=s.submitted_at,
            graded_at=s.graded_at,
        )
        for s in subs
    ]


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
        .filter(AssignmentSubmission.id == submission_id, Classroom.teacher_id == current_user.id)
        .first()
    )
    if not sub or not sub.audio_object_name:
        raise HTTPException(status_code=404, detail="Recording not found")
    if minio_service is None:
        raise HTTPException(status_code=503, detail="Audio storage is unavailable")
    audio_bytes = minio_service.download_bytes(sub.audio_object_name)
    if audio_bytes is None:
        raise HTTPException(status_code=404, detail="Recording not found")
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
        .filter(AssignmentSubmission.id == submission_id, Classroom.teacher_id == current_user.id)
        .first()
    )
    if not sub:
        raise HTTPException(status_code=404, detail="Submission not found")

    if payload.teacher_grade is not None:
        sub.teacher_grade = payload.teacher_grade
    if payload.teacher_feedback is not None:
        sub.teacher_feedback = payload.teacher_feedback
    sub.status = "graded"
    sub.graded_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(sub)

    return SubmissionOut(
        id=str(sub.id),
        assignment_id=str(sub.assignment_id),
        student_id=str(sub.student_id),
        student_name=sub.student.full_name or sub.student.email.split("@")[0] if sub.student else "Unknown",
        status=sub.status,
        best_accuracy=sub.best_accuracy,
        best_phase=sub.best_phase,
        teacher_grade=sub.teacher_grade,
        teacher_feedback=sub.teacher_feedback,
        has_audio=bool(sub.audio_object_name),
        submitted_at=sub.submitted_at,
        graded_at=sub.graded_at,
    )
