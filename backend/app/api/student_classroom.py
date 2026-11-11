import uuid
from collections import defaultdict, deque
from datetime import datetime, timezone
from typing import Deque, List, Optional
from pydantic import BaseModel, Field
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.api.deps import get_current_active_student
from app.models.user import User
from app.models.discovery import Classroom, ClassMembership, ClassSongAssignment, AssignmentSubmission
from app.models.song import Song
from app.models.practice_session import PracticeSession

router = APIRouter(prefix="/students/me", tags=["student-classroom"])


# --- Schemas ---

class JoinClassRequest(BaseModel):
    join_code: str

class TeacherProfileOut(BaseModel):
    id: str
    name: str
    email: Optional[str] = None
    avatar: Optional[str] = None

class ClassmateOut(BaseModel):
    id: str
    name: str
    avatar_url: Optional[str] = None

class StudentAssignmentOut(BaseModel):
    id: str
    class_id: str
    class_name: str
    song_id: str
    song_title: str
    artist: Optional[str] = None
    cover_image_url: Optional[str] = None
    title: str
    instructions: Optional[str] = None
    target_phase: int = 1
    target_accuracy: Optional[float] = None
    due_date: Optional[str] = None
    status: str = "not_started"  # not_started, submitted, graded
    is_overdue: bool = False
    best_accuracy: Optional[float] = None
    best_phase: Optional[int] = None
    teacher_grade: Optional[str] = None
    teacher_feedback: Optional[str] = None
    submitted_at: Optional[str] = None

class StudentClassroomSummary(BaseModel):
    id: str
    name: str
    description: Optional[str] = None
    level: Optional[str] = None
    teacher_name: str
    student_count: int
    pending_assignments_count: int
    joined_at: Optional[str] = None

class StudentClassroomDetail(BaseModel):
    id: str
    name: str
    description: Optional[str] = None
    level: Optional[str] = None
    teacher: TeacherProfileOut
    classmates: List[ClassmateOut]
    assignments: List[StudentAssignmentOut]

class SubmitAssignmentRequest(BaseModel):
    practice_session_id: uuid.UUID


_join_attempts: dict[str, Deque[datetime]] = defaultdict(deque)
_JOIN_WINDOW_SECONDS = 60
_JOIN_LIMIT = 5


# Single-process development limiter; production needs shared Redis-backed limiting.
def _check_join_rate_limit(user_id: uuid.UUID) -> None:
    now = datetime.now(timezone.utc)
    attempts = _join_attempts[str(user_id)]
    while attempts and (now - attempts[0]).total_seconds() >= _JOIN_WINDOW_SECONDS:
        attempts.popleft()
    if len(attempts) >= _JOIN_LIMIT:
        raise HTTPException(status_code=429, detail="Unable to join classroom.")
    attempts.append(now)


# --- Endpoints ---

@router.post("/classes/join", response_model=StudentClassroomSummary)
def join_classroom_by_code(
    payload: JoinClassRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_student)
):
    _check_join_rate_limit(current_user.id)
    code = payload.join_code.strip().upper()
    cls = db.query(Classroom).filter(
        Classroom.join_code == code,
        Classroom.is_archived.is_(False),
    ).first()
    if not cls:
        raise HTTPException(status_code=400, detail="Unable to join classroom.")

    if not cls.join_code_enabled:
        raise HTTPException(status_code=400, detail="Unable to join classroom.")

    # Check if already a member
    membership = db.query(ClassMembership).filter(
        ClassMembership.class_id == cls.id,
        ClassMembership.user_id == current_user.id
    ).first()

    if membership:
        if membership.status != "active":
            membership.status = "active"
            membership.joined_at = datetime.now(timezone.utc)
            db.commit()
    else:
        membership = ClassMembership(
            class_id=cls.id,
            user_id=current_user.id,
            status="active"
        )
        db.add(membership)
        db.commit()

        # Auto-create pending submissions for active assignments
        for a in cls.assignments:
            sub = db.query(AssignmentSubmission).filter(
                AssignmentSubmission.assignment_id == a.id,
                AssignmentSubmission.student_id == current_user.id
            ).first()
            if not sub:
                db.add(AssignmentSubmission(assignment_id=a.id, student_id=current_user.id, status="not_started"))
        db.commit()

    active_members = [m for m in cls.memberships if m.status == "active"]
    pending_count = 0
    for a in cls.assignments:
        sub = db.query(AssignmentSubmission).filter(
            AssignmentSubmission.assignment_id == a.id,
            AssignmentSubmission.student_id == current_user.id
        ).first()
        if not sub or sub.status == "not_started":
            pending_count += 1

    return StudentClassroomSummary(
        id=str(cls.id),
        name=cls.name,
        description=cls.description,
        level=cls.level,
        teacher_name=cls.teacher.full_name or cls.teacher.email.split("@")[0] if cls.teacher else "Instructor",
        student_count=len(active_members),
        pending_assignments_count=pending_count,
        joined_at=membership.joined_at.strftime("%b %d, %Y") if membership.joined_at else "Recently"
    )


@router.get("/classes", response_model=List[StudentClassroomSummary])
def list_student_classrooms(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_student)
):
    memberships = (
        db.query(ClassMembership)
        .filter(ClassMembership.user_id == current_user.id, ClassMembership.status == "active")
        .order_by(ClassMembership.created_at.desc())
        .all()
    )

    result = []
    for m in memberships:
        cls = m.classroom
        if not cls:
            continue
        active_members = [mem for mem in cls.memberships if mem.status == "active"]
        
        # Count assignments pending for this student
        pending_count = 0
        for a in cls.assignments:
            sub = db.query(AssignmentSubmission).filter(
                AssignmentSubmission.assignment_id == a.id,
                AssignmentSubmission.student_id == current_user.id
            ).first()
            if not sub or sub.status == "not_started":
                pending_count += 1

        result.append(StudentClassroomSummary(
            id=str(cls.id),
            name=cls.name,
            description=cls.description,
            level=cls.level,
            teacher_name=cls.teacher.full_name or cls.teacher.email.split("@")[0] if cls.teacher else "Instructor",
            student_count=len(active_members),
            pending_assignments_count=pending_count,
            joined_at=m.joined_at.strftime("%b %d, %Y") if m.joined_at else "Recently"
        ))

    return result


@router.get("/classes/{class_id}", response_model=StudentClassroomDetail)
def get_student_classroom_detail(
    class_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_student)
):
    membership = db.query(ClassMembership).filter(
        ClassMembership.class_id == class_id,
        ClassMembership.user_id == current_user.id,
        ClassMembership.status == "active"
    ).first()
    if not membership:
        raise HTTPException(status_code=403, detail="You are not enrolled in this classroom.")

    cls = membership.classroom
    teacher = cls.teacher
    teacher_profile = TeacherProfileOut(
        id=str(teacher.id) if teacher else "",
        name=teacher.full_name or teacher.email.split("@")[0] if teacher else "Instructor",
        email=teacher.email if teacher else None,
        avatar=(teacher.full_name or teacher.email)[0].upper() if teacher else "T"
    )

    # Classmates: minimal privacy-preserving profiles
    classmates = []
    for m in cls.memberships:
        if m.status != "active" or m.user_id == current_user.id:
            continue
        u = m.user
        if u:
            classmates.append(ClassmateOut(
                id=str(u.id),
                name=u.full_name or u.email.split("@")[0],
                avatar_url=u.avatar_url
            ))

    # Class assignments
    assignments = []
    for a in cls.assignments:
        song = a.song
        sub = db.query(AssignmentSubmission).filter(
            AssignmentSubmission.assignment_id == a.id,
            AssignmentSubmission.student_id == current_user.id
        ).first()

        assignments.append(StudentAssignmentOut(
            id=str(a.id),
            class_id=str(cls.id),
            class_name=cls.name,
            song_id=str(a.song_id),
            song_title=song.title if song else "Practice Piece",
            artist=song.artist if song else None,
            cover_image_url=getattr(song, "cover_image_url", None),
            title=a.title or (song.title if song else "Song Assignment"),
            instructions=a.instructions,
            target_phase=a.target_phase or 1,
            target_accuracy=a.target_accuracy,
            due_date=a.due_date.isoformat() if a.due_date else None,
            status=sub.status if sub else "not_started",
            is_overdue=bool(
                a.due_date
                and a.due_date < datetime.now(timezone.utc)
                and (not sub or sub.status not in {"submitted", "graded"})
            ),
            best_accuracy=sub.best_accuracy if sub else None,
            best_phase=sub.best_phase if sub else None,
            teacher_grade=sub.teacher_grade if sub else None,
            teacher_feedback=sub.teacher_feedback if sub else None,
            submitted_at=sub.submitted_at.isoformat() if sub and sub.submitted_at else None,
        ))

    return StudentClassroomDetail(
        id=str(cls.id),
        name=cls.name,
        description=cls.description,
        level=cls.level,
        teacher=teacher_profile,
        classmates=classmates,
        assignments=assignments
    )


@router.get("/assignments", response_model=List[StudentAssignmentOut])
def list_student_assignments(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_student)
):
    enrolled_class_ids = (
        db.query(ClassMembership.class_id)
        .filter(ClassMembership.user_id == current_user.id, ClassMembership.status == "active")
        .all()
    )
    class_ids = [r[0] for r in enrolled_class_ids]
    if not class_ids:
        return []

    assignments = (
        db.query(ClassSongAssignment)
        .filter(ClassSongAssignment.class_id.in_(class_ids))
        .order_by(ClassSongAssignment.created_at.desc())
        .all()
    )

    result = []
    for a in assignments:
        song = a.song
        cls = a.classroom
        sub = db.query(AssignmentSubmission).filter(
            AssignmentSubmission.assignment_id == a.id,
            AssignmentSubmission.student_id == current_user.id
        ).first()

        result.append(StudentAssignmentOut(
            id=str(a.id),
            class_id=str(cls.id) if cls else "",
            class_name=cls.name if cls else "Class",
            song_id=str(a.song_id),
            song_title=song.title if song else "Practice Piece",
            artist=song.artist if song else None,
            cover_image_url=getattr(song, "cover_image_url", None),
            title=a.title or (song.title if song else "Song Assignment"),
            instructions=a.instructions,
            target_phase=a.target_phase or 1,
            target_accuracy=a.target_accuracy,
            due_date=a.due_date.isoformat() if a.due_date else None,
            status=sub.status if sub else "not_started",
            is_overdue=bool(
                a.due_date
                and a.due_date < datetime.now(timezone.utc)
                and (not sub or sub.status not in {"submitted", "graded"})
            ),
            best_accuracy=sub.best_accuracy if sub else None,
            best_phase=sub.best_phase if sub else None,
            teacher_grade=sub.teacher_grade if sub else None,
            teacher_feedback=sub.teacher_feedback if sub else None,
            submitted_at=sub.submitted_at.isoformat() if sub and sub.submitted_at else None,
        ))

    return result


@router.post("/assignments/{assignment_id}/submit", response_model=StudentAssignmentOut)
def submit_assignment(
    assignment_id: uuid.UUID,
    payload: SubmitAssignmentRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_student)
):
    ca = db.query(ClassSongAssignment).filter(ClassSongAssignment.id == assignment_id).first()
    if not ca:
        raise HTTPException(status_code=404, detail="Assignment not found")

    membership = db.query(ClassMembership).filter(
        ClassMembership.class_id == ca.class_id,
        ClassMembership.user_id == current_user.id,
        ClassMembership.status == "active"
    ).first()
    if not membership:
        raise HTTPException(status_code=403, detail="You are not enrolled in this classroom.")

    sub = db.query(AssignmentSubmission).filter(
        AssignmentSubmission.assignment_id == ca.id,
        AssignmentSubmission.student_id == current_user.id
    ).first()

    if not sub:
        sub = AssignmentSubmission(assignment_id=ca.id, student_id=current_user.id)
        db.add(sub)

    session = db.query(PracticeSession).filter(
        PracticeSession.id == payload.practice_session_id,
        PracticeSession.user_id == current_user.id,
        PracticeSession.song_id == ca.song_id,
        PracticeSession.phase == (ca.target_phase or 1),
    ).first()
    if not session:
        raise HTTPException(status_code=400, detail="A matching practice session is required.")

    now = datetime.now(timezone.utc)
    sub.status = "submitted"
    sub.submitted_at = now

    sub.best_accuracy = session.accuracy
    sub.best_phase = session.phase
    sub.practice_session_id = session.id

    db.commit()
    db.refresh(sub)

    song = ca.song
    cls = ca.classroom
    return StudentAssignmentOut(
        id=str(ca.id),
        class_id=str(cls.id) if cls else "",
        class_name=cls.name if cls else "Class",
        song_id=str(ca.song_id),
        song_title=song.title if song else "Practice Piece",
        artist=song.artist if song else None,
        cover_image_url=getattr(song, "cover_image_url", None),
        title=ca.title or (song.title if song else "Song Assignment"),
        instructions=ca.instructions,
        target_phase=ca.target_phase or 1,
        target_accuracy=ca.target_accuracy,
        due_date=ca.due_date.isoformat() if ca.due_date else None,
        status=sub.status,
        is_overdue=False,
        best_accuracy=sub.best_accuracy,
        best_phase=sub.best_phase,
        teacher_grade=sub.teacher_grade,
        teacher_feedback=sub.teacher_feedback,
        submitted_at=sub.submitted_at.isoformat() if sub.submitted_at else None,
    )
