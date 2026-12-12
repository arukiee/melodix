import uuid
from datetime import datetime, timezone
from sqlalchemy import Boolean, Column, String, Integer, Float, Text, DateTime, ForeignKey
from app.models.json_type import ConditionalJSON, ConditionalUUID, ConditionalVector
from sqlalchemy.orm import relationship
from app.core.database import Base
from app.models.lesson import lesson_song

class Song(Base):
    __tablename__ = "songs"

    id = Column(ConditionalUUID, primary_key=True, default=uuid.uuid4)
    
    title = Column(String(255), nullable=False, index=True)
    composer = Column(String(255), nullable=True)
    artist = Column(String(255), nullable=True, index=True)
    album = Column(String(255), nullable=True)
    genre = Column(String(100), nullable=True, index=True)
    mood = Column(String(100), nullable=True, index=True)
    language = Column(String(80), nullable=True, index=True)
    difficulty = Column(String(50), nullable=True, index=True)
    
    bpm = Column(Integer, nullable=True)
    tempo = Column(Integer, nullable=True, index=True)
    key_signature = Column(String(20), nullable=True)
    time_signature = Column(String(20), nullable=True)
    duration = Column(Integer, nullable=True) # in seconds
    
    source_type = Column(String(50), nullable=True) # MIDI, MUSICXML
    file_url = Column(String(1024), nullable=True)
    thumbnail_url = Column(String(1024), nullable=True)
    artwork_url = Column(String(1024), nullable=True)
    skills = Column(ConditionalJSON, default=list)
    available_arrangements = Column(ConditionalJSON, default=list)
    is_learnable = Column(Boolean, default=True, index=True)
    is_public = Column(Boolean, default=True, nullable=False, index=True)
    created_by = Column(ConditionalUUID, ForeignKey("users.id"), nullable=True, index=True)
    published_at = Column(DateTime(timezone=True), nullable=True)
    deleted_at = Column(DateTime(timezone=True), nullable=True)
    embedding = Column(ConditionalVector(768), nullable=True)

    educational_category = Column(String(100), default="Beginner Foundation", index=True)
    learning_objectives = Column(ConditionalJSON, default=list)  # e.g. ["Master 3/4 waltz rhythm", "Execute smooth legato phrasing"]
    skills_required = Column(ConditionalJSON, default=list)      # e.g. ["5-Finger Position", "Treble Staff"]
    skills_reinforced = Column(ConditionalJSON, default=list)    # e.g. ["Hands Together", "Waltz Meter"]
    prerequisite_lesson_slugs = Column(ConditionalJSON, default=list) # e.g. ["minuet-in-g-section-a"]
    mastery_threshold_percentage = Column(Float, default=85.0)
    missions = Column(ConditionalJSON, default=list)             # Structured learning tasks per hand/phrase
    sections = Column(ConditionalJSON, default=list)
    steps = Column(ConditionalJSON, default=list)
    adaptive_thresholds = Column(ConditionalJSON, default=dict)
    
    # Structured AI Evaluation Criteria
    # ai_coaching_focus: {
    #   "primary_skills": ["Rhythm", "Legato"],
    #   "common_errors": ["Rushing measure 8", "Weak left hand drone chord"],
    #   "feedback_priorities": ["Timing", "Dynamics", "Fingering"]
    # }
    ai_coaching_focus = Column(ConditionalJSON, default=dict)
    teacher_notes = Column(Text, nullable=True)
    
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), index=True)
    updated_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))

    # Relationships
    lessons = relationship("Lesson", secondary=lesson_song, back_populates="songs")
    files = relationship("SongFile", back_populates="song", cascade="all, delete-orphan", lazy="selectin")
    difficulty_info = relationship("SongDifficulty", back_populates="song", uselist=False, cascade="all, delete-orphan", lazy="joined")
    techniques = relationship("SongTechnique", back_populates="song", cascade="all, delete-orphan", lazy="selectin")
    skill_records = relationship("Skill", secondary="song_skill", back_populates="songs", lazy="selectin")
    events = relationship("SongEvent", back_populates="song", cascade="all, delete-orphan", lazy="selectin")
    ground_truth_meta = relationship("SongGroundTruthMeta", back_populates="song", uselist=False, cascade="all, delete-orphan", lazy="joined")
    analytics = relationship("SongAnalytics", back_populates="song", uselist=False, lazy="joined")
