"""Student-facing API: sessions, stats, progress."""

import math
from datetime import datetime, timezone, timedelta
from typing import List, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.mastery_config import (
    MASTERY_ACCURACY_THRESHOLD, MASTERY_TEMPO_THRESHOLD,
    MASTERY_MIN_SESSIONS, MASTERY_ROLLING_WINDOW,
    XP_PER_ACCURACY_POINT, STREAK_RESET_HOURS,
)
from app.api.deps import get_current_user
from app.models.user import User
from app.models.song import Song
from app.models.practice_session import PracticeSession
from app.models.discovery import SongLearningProgress
from app.schemas.progress import (
    PracticeSessionCreate, PracticeSessionOut,
    SongProgressOut, PhaseProgress, StudentStatsOut,
)

router = APIRouter(prefix="/students/me", tags=["student-progress"])


def _get_level(xp: int) -> tuple[int, str]:
    thresholds = [0, 200, 500, 1000, 2000, 3500, 5000]
    titles = ["Beginner", "Novice", "Learner", "Intermediate", "Advanced", "Expert", "Maestro"]
    level = 1
    for i, t in enumerate(thresholds):
        if xp >= t:
            level = i + 1
    return level, titles[min(level - 1, len(titles) - 1)]


def _update_song_progress(db: Session, user_id, song_id):
    """Recompute per-phase rolling averages and mastery for a song."""
    progress = db.query(SongLearningProgress).filter(
        SongLearningProgress.user_id == user_id,
        SongLearningProgress.song_id == song_id,
    ).first()
    if not progress:
        progress = SongLearningProgress(user_id=user_id, song_id=song_id)
        db.add(progress)
        db.flush()

    song = db.query(Song).filter(Song.id == song_id).first()
    target_bpm = song.bpm if song else None
    now = datetime.now(timezone.utc)

    for phase in (1, 2, 3):
        sessions = (
            db.query(PracticeSession)
            .filter(
                PracticeSession.user_id == user_id,
                PracticeSession.song_id == song_id,
                PracticeSession.phase == phase,
            )
            .order_by(PracticeSession.created_at.desc())
            .limit(MASTERY_ROLLING_WINDOW)
            .all()
        )

        if sessions:
            rolling_avg = min(100.0, sum(s.accuracy for s in sessions) / len(sessions))
        else:
            rolling_avg = 0.0

        setattr(progress, f"phase{phase}_accuracy", rolling_avg)

        # Check mastery: need >= MASTERY_MIN_SESSIONS total sessions for this phase
        total_count = (
            db.query(func.count(PracticeSession.id))
            .filter(
                PracticeSession.user_id == user_id,
                PracticeSession.song_id == song_id,
                PracticeSession.phase == phase,
            )
            .scalar()
        )

        meets_accuracy = rolling_avg >= MASTERY_ACCURACY_THRESHOLD
        meets_tempo = True
        if target_bpm:
            # Check if latest session's BPM meets tempo gate
            latest = sessions[0] if sessions else None
            if latest and latest.bpm:
                meets_tempo = latest.bpm >= (target_bpm * MASTERY_TEMPO_THRESHOLD / 100)
            else:
                meets_tempo = False

        mastered_at_field = f"phase{phase}_mastered_at"
        if total_count >= MASTERY_MIN_SESSIONS and meets_accuracy and meets_tempo:
            # Sticky: only set if not already set
            if not getattr(progress, mastered_at_field):
                setattr(progress, mastered_at_field, now)
        # Don't clear mastered_at — it's sticky

    # Song-level mastery
    all_mastered = all(
        getattr(progress, f"phase{p}_mastered_at") is not None
        for p in (1, 2, 3)
    )
    if all_mastered and not progress.mastered:
        progress.mastered = True
        progress.mastered_at = now

    progress.last_played_at = now
    db.flush()


@router.post("/sessions", response_model=PracticeSessionOut, status_code=201)
def record_session(
    payload: PracticeSessionCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    xp = round(payload.accuracy * XP_PER_ACCURACY_POINT)
    session = PracticeSession(
        user_id=current_user.id,
        song_id=payload.song_id,
        lesson_id=payload.lesson_id,
        phase=payload.phase,
        accuracy=payload.accuracy,
        pitch_score=payload.pitch_score,
        rhythm_score=payload.rhythm_score,
        bpm=payload.bpm,
        target_bpm=payload.target_bpm,
        duration_seconds=payload.duration_seconds,
        xp_earned=xp,
    )
    db.add(session)
    db.flush()

    _update_song_progress(db, current_user.id, payload.song_id)
    db.commit()
    db.refresh(session)

    return PracticeSessionOut(
        id=str(session.id),
        song_id=str(session.song_id),
        phase=session.phase,
        accuracy=session.accuracy,
        pitch_score=session.pitch_score,
        rhythm_score=session.rhythm_score,
        bpm=session.bpm,
        target_bpm=session.target_bpm,
        duration_seconds=session.duration_seconds,
        xp_earned=session.xp_earned,
        lesson_id=str(session.lesson_id) if session.lesson_id else None,
        created_at=session.created_at,
    )


@router.get("/sessions", response_model=List[PracticeSessionOut])
def list_sessions(
    limit: int = Query(20, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    sessions = (
        db.query(PracticeSession)
        .filter(PracticeSession.user_id == current_user.id)
        .order_by(PracticeSession.created_at.desc())
        .limit(limit)
        .all()
    )
    return [
        PracticeSessionOut(
            id=str(s.id), song_id=str(s.song_id), phase=s.phase,
            accuracy=s.accuracy, pitch_score=s.pitch_score,
            rhythm_score=s.rhythm_score, bpm=s.bpm, target_bpm=s.target_bpm,
            duration_seconds=s.duration_seconds, xp_earned=s.xp_earned,
            lesson_id=str(s.lesson_id) if s.lesson_id else None,
            created_at=s.created_at,
        )
        for s in sessions
    ]


@router.get("/stats", response_model=StudentStatsOut)
def get_stats(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    uid = current_user.id

    total_xp = db.query(func.coalesce(func.sum(PracticeSession.xp_earned), 0)).filter(
        PracticeSession.user_id == uid
    ).scalar()

    total_sessions = db.query(func.count(PracticeSession.id)).filter(
        PracticeSession.user_id == uid
    ).scalar()

    total_seconds = db.query(func.coalesce(func.sum(PracticeSession.duration_seconds), 0)).filter(
        PracticeSession.user_id == uid
    ).scalar()

    # Streak: count consecutive days with at least one session, going backwards from today
    streak = 0
    if total_sessions > 0:
        # Get distinct practice dates (as date strings for SQLite compat)
        dates_raw = (
            db.query(func.date(PracticeSession.created_at))
            .filter(PracticeSession.user_id == uid)
            .distinct()
            .order_by(func.date(PracticeSession.created_at).desc())
            .all()
        )
        if dates_raw:
            from datetime import date as date_type
            dates = []
            for row in dates_raw:
                d = row[0]
                if isinstance(d, str):
                    dates.append(date_type.fromisoformat(d))
                else:
                    dates.append(d)

            today = datetime.now(timezone.utc).date()
            # Allow today or yesterday as the start
            if dates[0] >= today - timedelta(days=1):
                streak = 1
                for i in range(1, len(dates)):
                    if dates[i - 1] - dates[i] == timedelta(days=1):
                        streak += 1
                    else:
                        break

    songs_mastered = db.query(func.count(SongLearningProgress.id)).filter(
        SongLearningProgress.user_id == uid,
        SongLearningProgress.mastered == True,
    ).scalar()

    songs_in_progress = db.query(func.count(SongLearningProgress.id)).filter(
        SongLearningProgress.user_id == uid,
        SongLearningProgress.mastered == False,
    ).scalar()

    level, title = _get_level(total_xp)

    return StudentStatsOut(
        total_xp=total_xp,
        streak=streak,
        total_sessions=total_sessions,
        total_practice_minutes=total_seconds // 60,
        songs_mastered=songs_mastered,
        songs_in_progress=songs_in_progress,
        level=level,
        level_title=title,
    )


@router.get("/progress", response_model=List[SongProgressOut])
def get_progress(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    uid = current_user.id
    rows = (
        db.query(SongLearningProgress)
        .filter(SongLearningProgress.user_id == uid)
        .order_by(SongLearningProgress.last_played_at.desc())
        .all()
    )

    result = []
    for r in rows:
        song = db.query(Song).filter(Song.id == r.song_id).first()
        song_title = song.title if song else "Unknown"

        phases = []
        for p in (1, 2, 3):
            acc = getattr(r, f"phase{p}_accuracy") or 0.0
            m_at = getattr(r, f"phase{p}_mastered_at")
            count = (
                db.query(func.count(PracticeSession.id))
                .filter(
                    PracticeSession.user_id == uid,
                    PracticeSession.song_id == r.song_id,
                    PracticeSession.phase == p,
                )
                .scalar()
            )
            phases.append(PhaseProgress(
                phase=p, accuracy=acc, mastered=m_at is not None,
                mastered_at=m_at, session_count=count,
            ))

        result.append(SongProgressOut(
            song_id=str(r.song_id), song_title=song_title, phases=phases,
            mastered=r.mastered or False, mastered_at=r.mastered_at,
            last_played_at=r.last_played_at,
        ))

    return result
