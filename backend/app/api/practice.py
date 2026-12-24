import uuid
import math
from datetime import datetime, timezone
from uuid import UUID
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from app.api.student_progress import save_scored_session
from app.api.student_classroom import assigned_work
from app.schemas.progress import PracticeSessionCreate
from app.services.music_engine.note_alignment import midi_number
from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.core.database import get_db
from app.api.deps import get_current_user, visible_song
from app.models.user import User
from app.models.practice_session import PracticeSession
from app.models.practice_note_result import PracticeNoteResult
from app.models.song import Song
from app.models.processing_job import ProcessingJob
from app.models.transcription import Transcription
from app.models.transcription_note import TranscriptionNote
from app.services.song_patterns import song_review_rounds
from app.services.student_summary import skill_mastery, weak_notes
from app.api.course import _available, _progress, select_course_path
from app.db.course_pilot import PILOT_HREF
from app.services.music_engine.practice_scorer import (
    score_segment,
    build_session_summary,
)
from app.services.music_engine.practice_session_service import (
    complete_job_mission, scored_attempt,
    record_job_score,
    start_job_session,
    complete_song_mission,
    curriculum_for_job,
    curriculum_for_song,
    arrangement_status,
    reviewable_midi,
    record_song_score,
    start_song_session,
)

router = APIRouter(prefix="/practice", tags=["practice"])

# --- Schemas ---
class PracticeSessionResponse(BaseModel):
    model_config = ConfigDict(extra="allow")
    lesson_id: str
    overall_progress: float
    phases: List[Dict[str, Any]] = []
    levels: List[Dict[str, Any]] = []
    lyricAlignment: Optional[Dict[str, Any]] = None
    phrases: List[Dict[str, Any]] = []
    processing_job_id: Optional[str] = None
    song_id: Optional[str] = None
    current_mission_id: Optional[str] = None
    current_level_id: Optional[str] = None
    completed_mission_ids: List[str] = []
    mission_scores: Dict[str, Any] = {}
    attempts: Dict[str, Any] = {}

class MissionUpdatePayload(BaseModel):
    reviewed_mission_id: Optional[str] = None
    status: str
    score: Optional[float] = None


class NoteResultIn(BaseModel):
    exercise_id: Optional[UUID] = None
    expected_pitch: int
    played_pitch: Optional[int] = None
    result_type: str = Field(pattern="^(correct|wrong_pitch|early|late|missed)$")
    timing_offset_ms: Optional[int] = None
    transcription_note_id: Optional[int] = None


def _own_job(db: Session, job_id: UUID, user: User) -> None:
    """A processed job (and the private song made from it) exists only for the user who ran it."""
    if not db.query(ProcessingJob.id).filter(ProcessingJob.id == job_id, ProcessingJob.user_id == user.id).first():
        raise HTTPException(status_code=404, detail="Processing job not found.")


def _mission_reference(curriculum: dict, mission_id: str, tempo_scale: float) -> tuple[dict, list[dict]]:
    """The server's own notes for a mission, so a client cannot score against notes it chose."""
    mission = next((m for level in curriculum["levels"] for m in level["missions"] if m["id"] == mission_id), None)
    if not mission or not mission["expectedEvents"]:
        raise HTTPException(status_code=409, detail="This part is unavailable. Reopen the song.")
    return mission, [{"note_id": e.get("note_id"), "event_id": e["id"], "hand": e.get("hand"), "note": e["note"], "onset": e["relative_time"] / tempo_scale,
             "duration": e["duration"] / tempo_scale, "velocity": 64} for e in mission["expectedEvents"]]


def _check_arrangement(db: Session, song: Song, reviewed: str | None, mission: str | None):
    if reviewable_midi(song):
        if not mission or reviewed != mission:
            raise HTTPException(status_code=409, detail="Review this MIDI part before scoring.")
    elif arrangement_status(db, song) != "validated":
        raise HTTPException(status_code=409, detail="Preview only. Upload a checked MIDI arrangement to practise.")


@router.post("/adaptive")
def create_adaptive_practice(db: Session = Depends(get_db), current_user: User = Depends(get_current_user),
                             song_id: Optional[UUID] = None):
    """Build seven review rounds and three confidence rounds from note mastery, or from one song's mistakes."""
    if song_id is not None:
        song = visible_song(db, song_id, current_user)
        return song_review_rounds(db, current_user.id, song, datetime.now(timezone.utc))
    # Rounds must name lessons from the same path /course/lessons/{slug}/attempts saves answers to.
    course = select_course_path(db, current_user.id)
    if course.version == "pilot-v1":
        return {"title": "Unit 1 preview", "rounds": [], "preview_href": PILOT_HREF}
    lessons = course.lessons
    first_lesson = {}
    for lesson in lessons:
        for exercise in lesson.exercises:
            concept = (exercise.content or {}).get("concept") or {}
            note = concept.get("target_note") or concept.get("note")
            if note:
                first_lesson.setdefault(note.upper(), lesson)
    # Same unlock rule as the attempts endpoint, so no round's answer is refused as locked.
    lesson_for_note = {
        note: lesson.slug for note, lesson in first_lesson.items()
        if _progress(db, current_user.id, lesson).status != "locked" or _available(db, current_user.id, lessons, lesson)
    }
    skills = skill_mastery(db, current_user.id, datetime.now(timezone.utc))
    due = weak_notes(skills)
    if not due:
        return {"title": "Nothing to review right now", "rounds": []}
    weak = [note for note in due if note in lesson_for_note]
    mastered = sorted(
        (note for note in lesson_for_note if skills.get(note, {}).get("level") == "Mastered"),
        key=lambda note: (-skills[note]["strength"], note),
    )
    if not weak or not mastered:
        raise HTTPException(status_code=422, detail="Finish more lessons so we can find notes to practice.")
    rounds = []
    for index in range(10):
        note = weak[index % len(weak)] if index < 7 else mastered[(index - 7) % len(mastered)]
        target_name = note.rstrip("0123456789")
        options = [target_name] + [name for name in ("C", "D", "E", "F", "G") if name != target_name]
        rounds.append({"step": "find" if index % 2 == 0 else "name", "target_note": note,
                       "lesson_slug": lesson_for_note[note], "options": options[:5]})
    return {"title": "Practice your weak notes", "rounds": rounds}


@router.post("/sessions/{session_id}/note-results", status_code=201)
def save_note_results(
    session_id: UUID,
    results: List[NoteResultIn],
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    session = db.query(PracticeSession).filter(
        PracticeSession.id == session_id,
        PracticeSession.user_id == current_user.id,
    ).first()
    if session is None:
        raise HTTPException(status_code=404, detail="Practice session not found")
    if db.query(PracticeNoteResult.id).filter_by(practice_session_id=session.id).first():
        raise HTTPException(status_code=409, detail="Results already saved.")
    note_ids = {result.transcription_note_id for result in results} - {None}
    if note_ids:
        song_note_ids = {note_id for (note_id,) in db.query(TranscriptionNote.id).join(
            Transcription, Transcription.id == TranscriptionNote.transcription_id,
        ).filter(TranscriptionNote.id.in_(note_ids), Transcription.song_id == session.song_id)}
        if note_ids - song_note_ids:
            raise HTTPException(status_code=422, detail="A note result names a note that is not in this song.")
    db.add_all([
        PracticeNoteResult(
            practice_session_id=session.id,
            user_id=current_user.id,
            exercise_id=result.exercise_id,
            expected_pitch=result.expected_pitch,
            played_pitch=result.played_pitch,
            result_type=result.result_type,
            timing_offset_ms=result.timing_offset_ms,
            transcription_note_id=result.transcription_note_id,
        )
        for result in results
    ])
    db.commit()
    return {"saved": len(results)}


def session_review_facts(db: Session, session_id) -> dict:
    """Facts for the end-of-song review, from the run's saved note results (also shown to the teacher)."""
    from app.services.ai_coach.coaching_service import song_session_facts
    rows = db.query(PracticeNoteResult).filter(PracticeNoteResult.practice_session_id == session_id).all()
    note_ids = {row.transcription_note_id for row in rows} - {None}
    notes = db.query(TranscriptionNote.id, TranscriptionNote.start_time, TranscriptionNote.measure_number).filter(
        TranscriptionNote.id.in_(note_ids)).all() if note_ids else []
    return song_session_facts(rows, {n.id: n.start_time for n in notes},
                              {n.id: n.measure_number for n in notes if n.measure_number is not None})


@router.post("/sessions/{session_id}/coach")
async def coach_song_session(session_id: UUID, db: Session = Depends(get_db),
                             current_user: User = Depends(get_current_user)):
    """End-of-song coach review for one of the learner's own runs."""
    from app.services.ai_coach.coaching_service import encourage, song_feedback
    session = db.query(PracticeSession).filter(
        PracticeSession.id == session_id, PracticeSession.user_id == current_user.id).first()
    if session is None:
        raise HTTPException(status_code=404, detail="Practice session not found")
    facts = session_review_facts(db, session.id)
    return {**await encourage(song_feedback(facts), facts["accuracy"] >= 80), "facts": facts}


# ---------------------------------------------------------------------------
# /practice/score  — per-segment scoring schemas
# ---------------------------------------------------------------------------

class StudentNoteEvent(BaseModel):
    """One note event as output by the CNN-BiLSTM / Transcriber."""
    note: str = Field(max_length=5)
    onset: float = Field(ge=0)    # seconds from start of the buffered chunk
    velocity: int = Field(default=64, ge=0, le=127)  # MIDI velocity 0-127
    duration: Optional[float] = Field(default=None, ge=0)

    @model_validator(mode="after")
    def validate_finite_values(self):
        if not math.isfinite(self.onset) or (
            self.duration is not None and not math.isfinite(self.duration)
        ):
            raise ValueError("onset and duration must be finite")
        return self


class ScoreRequest(BaseModel):
    """
    Body sent by the client after transcribing or recording play.
    """
    model_config = ConfigDict(extra="forbid")
    attempt_id: Optional[UUID] = None
    assignment_id: Optional[UUID] = None
    segment_id: str
    processing_job_id: Optional[UUID] = None
    song_id: Optional[UUID] = None
    mission_id: Optional[str] = None
    reviewed_mission_id: Optional[str] = None
    tempo_scale: float = Field(default=1, ge=0.25, le=1)
    student_notes: List[StudentNoteEvent] = Field(min_length=1)
    reference_notes: List[StudentNoteEvent] = []  # legacy echo, never an answer key
    prior_segment_scores: Optional[List[Dict[str, Any]]] = None

    @model_validator(mode="after")
    def validate_target(self):
        if (self.song_id is None) == (self.processing_job_id is None):
            raise ValueError("Exactly one of song_id or processing_job_id is required")
        return self


class NoteErrorTag(BaseModel):
    position: int
    reference_index: Optional[int] = None
    student_index: Optional[int] = None
    ref_note: Optional[str]
    stu_note: Optional[str]
    classification: str = "correct"
    tags: List[str]


class SegmentScoreResponse(BaseModel):
    segment_id: str
    accuracy_score: float           # 0.0 – 1.0
    expressiveness_score: Optional[float]     # 0.0 – 5.0, unavailable without sufficient timing data
    error_tags: List[NoteErrorTag]


class SessionSummary(BaseModel):
    overall_accuracy: float
    overall_expressiveness: Optional[float]
    segments_scored: int


class ScoreResponse(BaseModel):
    session_id: Optional[UUID] = None
    segment: SegmentScoreResponse
    session_summary: Optional[SessionSummary] = None

# --- Catalog / Seeded song practice endpoints ---
@router.get("/songs/{song_id}", response_model=PracticeSessionResponse)
def get_song_practice(
    song_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Start or resume practice for a hand-authored or seeded catalog song."""
    visible_song(db, song_id, current_user)
    try:
        return start_song_session(db, current_user.id, song_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.patch("/songs/{song_id}/missions/{mission_id}", response_model=PracticeSessionResponse)
def update_song_mission(
    song_id: UUID,
    mission_id: str,
    payload: MissionUpdatePayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Advance mission status and store scores for a song practice session."""
    if payload.status not in {"completed", "in_progress"}:
        raise HTTPException(status_code=400, detail="Only completed or in_progress mission updates are supported")
    if payload.status == "in_progress":
        return get_song_practice(song_id, db, current_user)
    song = visible_song(db, song_id, current_user)
    _check_arrangement(db, song, payload.reviewed_mission_id, mission_id)
    try:
        return complete_song_mission(db, current_user.id, song_id, mission_id, payload.score)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


# --- Generated-song practice endpoints ---
@router.get("/jobs/{job_id}", response_model=PracticeSessionResponse)
def get_job_practice(
    job_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Start or resume practice for the curriculum created from this job."""
    _own_job(db, job_id, current_user)
    try:
        return start_job_session(db, current_user.id, job_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.patch("/jobs/{job_id}/missions/{mission_id}", response_model=PracticeSessionResponse)
def update_job_mission(
    job_id: UUID,
    mission_id: str,
    payload: MissionUpdatePayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if payload.status not in {"completed", "in_progress"}:
        raise HTTPException(status_code=400, detail="Only completed or in_progress mission updates are supported")
    if payload.status == "in_progress":
        return get_job_practice(job_id, db, current_user)
    _own_job(db, job_id, current_user)
    try:
        return complete_job_mission(db, current_user.id, job_id, mission_id, payload.score)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


# ---------------------------------------------------------------------------
# POST /practice/score
# ---------------------------------------------------------------------------

@router.post("/score", response_model=ScoreResponse)
def score_practice_segment(
    payload: ScoreRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ScoreResponse:
    """
    Score one buffered segment of student play against its reference phrase.
    """
    student_dicts   = [n.model_dump() for n in payload.student_notes]
    session_id = None
    if payload.song_id:
        song = visible_song(db, payload.song_id, current_user)
        _check_arrangement(db, song, payload.reviewed_mission_id, payload.mission_id)
        _, curriculum = curriculum_for_song(db, song.id)
    else:
        _own_job(db, payload.processing_job_id, current_user)
        _, curriculum = curriculum_for_job(db, payload.processing_job_id)
    if not payload.mission_id or payload.segment_id != payload.mission_id:
        raise HTTPException(status_code=422, detail="A matching mission and segment are required.")
    mission, reference_dicts = _mission_reference(curriculum, payload.mission_id, payload.tempo_scale)
    if any((pitch := midi_number(n)) is None or not 0 <= pitch <= 127 for n in student_dicts):
        raise HTTPException(status_code=422, detail="Invalid piano note.")
    if any(b["onset"] < a["onset"] for a, b in zip(student_dicts, student_dicts[1:])):
        raise HTTPException(status_code=422, detail="Presses must be in time order.")
    if payload.song_id:
        if not payload.attempt_id:
            raise HTTPException(status_code=422, detail="An attempt ID is required.")
        phase = {"right": 1, "left": 2, "both": 3}[mission["handMode"]]
        if payload.assignment_id:
            assignment = assigned_work(db, current_user, payload.assignment_id)
            if assignment.song_id != song.id or (assignment.target_phase or 1) != phase:
                raise HTTPException(status_code=409, detail="Play the assigned song and hand.")
        session_id = uuid.uuid5(current_user.id, str(payload.attempt_id))

    seg_score = score_segment(
        segment_id     = payload.segment_id,
        student_notes  = student_dicts,
        reference_notes= reference_dicts,
    )

    session_summary_obj = None
    if payload.prior_segment_scores is not None:
        from app.services.music_engine.practice_scorer import SegmentScore
        prior = [
            SegmentScore(
                segment_id=s["segment_id"],
                accuracy_score=s["accuracy_score"],
                expressiveness_score=s["expressiveness_score"],
                error_tags=s["error_tags"],
            )
            for s in payload.prior_segment_scores
        ]
        all_scores = prior + [seg_score]
        summary = build_session_summary(all_scores)
        session_summary_obj = SessionSummary(**summary)

    target_id = payload.song_id or payload.processing_job_id
    if target_id and payload.mission_id:
        tags = [tag for error in seg_score.error_tags for tag in error["tags"]]
        total = max(1, len(seg_score.error_tags))
        pitch_accuracy = 1.0 - (tags.count("pitch_error") / total)
        timing_accuracy = 1.0 - (tags.count("timing_error") / total)
        try:
            if payload.song_id:
                outcomes = []
                for error in seg_score.error_tags:
                    i, j = error["reference_index"], error["student_index"]
                    ref = reference_dicts[i] if i is not None else {}
                    played = student_dicts[j] if j is not None else {}
                    outcomes.append({
                        "event_id": ref.get("event_id"), "hand": ref.get("hand"),
                        "note": ref.get("note"), "played": played.get("note"), "tags": error["tags"],
                        "onset": ref.get("onset"), "played_onset": played.get("onset"),
                        "duration": ref.get("duration"), "held": played.get("duration"),
                    })
                evidence = {"session_id": str(session_id), "notes": outcomes,
                            "assignment_id": str(payload.assignment_id) if payload.assignment_id else None}
                previous = scored_attempt(db, current_user.id, song.id, session_id)
                if previous:
                    if previous["mission_id"] != payload.mission_id or any(previous.get(k) != v for k, v in evidence.items()):
                        raise HTTPException(status_code=409, detail="Attempt ID already used for different events.")
                else:
                    session = save_scored_session(PracticeSessionCreate(
                        song_id=song.id, phase=phase, accuracy=seg_score.accuracy_score * 100,
                        pitch_score=pitch_accuracy * 100, rhythm_score=timing_accuracy * 100,
                        bpm=round(mission["bpm"] * payload.tempo_scale), target_bpm=round(mission["bpm"]),
                        duration_seconds=round(max(r["onset"] + r["duration"] for r in reference_dicts)),
                    ), db, current_user, session_id)
                    for outcome, ref in zip((o for o in outcomes if o["event_id"]), reference_dicts):
                        onset = outcome["played_onset"]
                        db.add(PracticeNoteResult(
                            practice_session_id=session.id, user_id=current_user.id,
                            expected_pitch=midi_number(ref), transcription_note_id=ref["note_id"],
                            played_pitch=midi_number({"note": outcome["played"]}) if onset is not None else None,
                            result_type=outcome["tags"][0],
                            timing_offset_ms=round((onset - ref["onset"]) * 1000) if onset is not None else None,
                        ))
                    record_song_score(db, current_user.id, song.id, payload.mission_id, pitch_accuracy,
                                      timing_accuracy, seg_score.accuracy_score, evidence)
            else:
                record_job_score(
                    db,
                    current_user.id,
                    payload.processing_job_id,
                    payload.mission_id,
                    pitch_accuracy,
                    timing_accuracy,
                    seg_score.accuracy_score,
                )
        except IntegrityError as exc:
            db.rollback()
            raise HTTPException(status_code=409, detail="Could not save this attempt. Check your recent sessions.") from exc
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    return ScoreResponse(
        session_id=session_id,
        segment=SegmentScoreResponse(
            segment_id           = seg_score.segment_id,
            accuracy_score       = seg_score.accuracy_score,
            expressiveness_score = seg_score.expressiveness_score,
            error_tags           = [
                NoteErrorTag(**t) for t in seg_score.error_tags
            ],
        ),
        session_summary=session_summary_obj,
    )
