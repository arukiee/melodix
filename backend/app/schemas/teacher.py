from uuid import UUID
from pydantic import BaseModel, ConfigDict
from typing import Optional, List, Dict, Any

class StudentSummary(BaseModel):
    id: str
    name: str
    email: str
    avatar: str
    lastActive: str
    lesson: str
    time: str
    accuracy: str
    status: str = "Not started"
    statusColor: str = "var(--status-neutral, #888)"
    struggling: bool = False
    weakNotes: List[str] = []
    accuracyAnswers: int = 0
    daysSinceActive: Optional[int] = None

class StudentDetailResponse(BaseModel):
    id: str
    name: str
    email: str
    avatar: str
    level: str
    joinDate: str = "Recent"
    lastActive: str
    stats: Dict[str, Any]
    status: str
    statusColor: str
    totalXp: int
    lessonsCompleted: int
    lessonsPlaced: int
    streak: int
    practiceMinutesToday: int
    practiceMinutes7d: int
    # None means fewer than 20 answers (accuracy) or 10 timed answers (response time): "not enough data yet".
    accuracyPercent: Optional[int] = None
    accuracyAnswers: int = 0
    averageResponseMs: Optional[int] = None
    struggling: bool = False
    weakNotes: List[str] = []
    upcomingAssignments: List[Dict[str, Any]] = []
    nextLesson: Optional[Dict[str, Any]] = None
    recentAnswers: List[Dict[str, Any]] = []

class TeacherDashboardResponse(BaseModel):
    teacher_name: str
    total_students: int
    need_review_count: int
    avg_accuracy: str
    to_grade_count: int = 0
    open_doubts_count: int = 0
    students: List[StudentSummary]

class ClassroomItem(BaseModel):
    id: str
    name: str
    description: Optional[str] = None
    level: Optional[str] = "All Levels"
    join_code: Optional[str] = None
    join_code_enabled: bool = True
    students: int = 0
    avgAccuracy: str = "--"
    avgPractice: str = "0 hrs"
    pendingAssignments: int = 0
    status: str = "Active"

class CreateClassRequest(BaseModel):
    name: str
    description: Optional[str] = None
    level: Optional[str] = None

class UpdateClassRequest(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    level: Optional[str] = None

class JoinCodeToggleRequest(BaseModel):
    enabled: bool

class AddStudentToClassRequest(BaseModel):
    student_id: Optional[str] = None
    email_or_username: Optional[str] = None

class ClassDetailResponse(BaseModel):
    id: str
    name: str
    description: str = ""
    level: Optional[str] = None
    join_code: Optional[str] = None
    join_code_enabled: bool = True
    students: int
    schedule: str = "Self-paced"
    members: List[Dict[str, Any]] = []
    assignments: List[Dict[str, Any]] = []

class TeacherAssignmentItem(BaseModel):
    id: str
    title: str
    description: Optional[str] = None
    category: Optional[str] = "Song"
    difficulty: Optional[str] = "INTERMEDIATE"
    estimated_duration: Optional[int] = 20
    class_name: Optional[str] = None
    class_id: Optional[str] = None
    song_id: Optional[str] = None
    target_phase: Optional[int] = 1
    target_accuracy: Optional[float] = None
    due_date: Optional[str] = None
    created_at: str
    status: Optional[str] = "Active"
    submissions_count: int = 0
    graded_count: int = 0

class CreateAssignmentPayload(BaseModel):
    target_student_id: Optional[UUID] = None
    title: Optional[str] = None
    instructions: Optional[str] = None
    due_date: Optional[str] = None
    target_class_id: str
    song_id: str
    target_phase: Optional[int] = 1
    target_accuracy: Optional[float] = None

class UpdateAssignmentPayload(BaseModel):
    title: Optional[str] = None
    instructions: Optional[str] = None
    due_date: Optional[str] = None
    target_phase: Optional[int] = None
    target_accuracy: Optional[float] = None
