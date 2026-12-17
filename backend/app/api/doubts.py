"""Doubts: students ask their class teacher questions; both sides reply in a thread."""
import uuid
from datetime import datetime, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_current_active_student, get_current_active_teacher
from app.core.database import get_db
from app.models.discovery import ClassMembership, Classroom, ClassSongAssignment, Doubt, DoubtMessage
from app.models.user import User

student_router = APIRouter(prefix="/students/me/doubts", tags=["doubts"])
teacher_router = APIRouter(prefix="/teacher/doubts", tags=["doubts"])


class DoubtIn(BaseModel):
    class_id: uuid.UUID
    body: str = Field(max_length=1000, pattern=r"\S")
    assignment_id: Optional[uuid.UUID] = None
    song_id: Optional[uuid.UUID] = None
    bar: Optional[int] = Field(None, ge=1)


class MessageIn(BaseModel):
    body: str = Field(max_length=1000, pattern=r"\S")


class MessageOut(BaseModel):
    author: str
    from_teacher: bool
    body: str
    created_at: datetime


class DoubtOut(BaseModel):
    id: str
    class_id: str
    class_name: str
    student_id: str
    student_name: str
    assignment_id: Optional[str] = None
    assignment_title: Optional[str] = None
    song_id: Optional[str] = None
    bar: Optional[int] = None
    status: str
    updated_at: datetime
    messages: List[MessageOut]


def _name(user: Optional[User]) -> str:
    return (user.full_name or user.email.split("@")[0]) if user else "Unknown"


def _out(doubt: Doubt) -> DoubtOut:
    assignment = doubt.assignment
    teacher_id = doubt.classroom.teacher_id
    return DoubtOut(
        id=str(doubt.id), class_id=str(doubt.class_id), class_name=doubt.classroom.name,
        student_id=str(doubt.student_id), student_name=_name(doubt.student),
        assignment_id=str(doubt.assignment_id) if doubt.assignment_id else None,
        assignment_title=(assignment.title or (assignment.song.title if assignment.song else None)) if assignment else None,
        song_id=str(doubt.song_id) if doubt.song_id else None, bar=doubt.bar,
        status=doubt.status, updated_at=doubt.updated_at,
        messages=[MessageOut(author=_name(m.author), from_teacher=m.author_id == teacher_id, body=m.body,
                             created_at=m.created_at) for m in doubt.messages],
    )


def _active_member(db: Session, class_id, user_id) -> bool:
    return db.query(ClassMembership).filter_by(class_id=class_id, user_id=user_id, status="active").first() is not None


def _add(db: Session, doubt: Doubt, author: User, body: str, status: str) -> DoubtOut:
    now = datetime.now(timezone.utc)
    doubt.messages.append(DoubtMessage(author_id=author.id, body=body.strip(), created_at=now))
    doubt.status, doubt.updated_at = status, now
    db.commit()
    db.refresh(doubt)
    return _out(doubt)


@student_router.get("", response_model=List[DoubtOut])
def my_doubts(class_id: Optional[uuid.UUID] = None, db: Session = Depends(get_db),
              current_user: User = Depends(get_current_active_student)):
    query = db.query(Doubt).filter(Doubt.student_id == current_user.id)
    if class_id:
        query = query.filter(Doubt.class_id == class_id)
    return [_out(d) for d in query.order_by(Doubt.updated_at.desc()).all()]


@student_router.post("", response_model=DoubtOut, status_code=201)
def ask(payload: DoubtIn, db: Session = Depends(get_db), current_user: User = Depends(get_current_active_student)):
    if not _active_member(db, payload.class_id, current_user.id):
        raise HTTPException(status_code=404, detail="Class not found")
    if payload.assignment_id:
        assignment = db.query(ClassSongAssignment).filter_by(id=payload.assignment_id, class_id=payload.class_id).first()
        if not assignment or assignment.target_student_id not in (None, current_user.id):
            raise HTTPException(status_code=404, detail="Assignment not found")
    doubt = Doubt(class_id=payload.class_id, student_id=current_user.id, assignment_id=payload.assignment_id,
                  song_id=payload.song_id, bar=payload.bar)
    db.add(doubt)
    return _add(db, doubt, current_user, payload.body, "open")


@student_router.post("/{doubt_id}/messages", response_model=DoubtOut)
def follow_up(doubt_id: uuid.UUID, payload: MessageIn, db: Session = Depends(get_db),
              current_user: User = Depends(get_current_active_student)):
    doubt = db.query(Doubt).filter_by(id=doubt_id, student_id=current_user.id).first()
    if not doubt or not _active_member(db, doubt.class_id, current_user.id):
        raise HTTPException(status_code=404, detail="Question not found")
    return _add(db, doubt, current_user, payload.body, "open")


def _teacher_doubts(db: Session, teacher_id):
    active = db.query(ClassMembership.user_id).filter(ClassMembership.class_id == Doubt.class_id,
                                                      ClassMembership.status == "active")
    return db.query(Doubt).join(Classroom, Classroom.id == Doubt.class_id).filter(
        Classroom.teacher_id == teacher_id, Doubt.student_id.in_(active))


@teacher_router.get("", response_model=List[DoubtOut])
def teacher_doubts(status: Optional[str] = Query(None, pattern="^(open|answered)$"), db: Session = Depends(get_db),
                   current_user: User = Depends(get_current_active_teacher)):
    query = _teacher_doubts(db, current_user.id)
    if status:
        query = query.filter(Doubt.status == status)
    return [_out(d) for d in query.order_by(Doubt.updated_at.desc()).all()]


@teacher_router.post("/{doubt_id}/messages", response_model=DoubtOut)
def reply(doubt_id: uuid.UUID, payload: MessageIn, db: Session = Depends(get_db),
          current_user: User = Depends(get_current_active_teacher)):
    doubt = _teacher_doubts(db, current_user.id).filter(Doubt.id == doubt_id).first()
    if not doubt:
        raise HTTPException(status_code=404, detail="Question not found")
    return _add(db, doubt, current_user, payload.body, "answered")
