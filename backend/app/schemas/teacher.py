from pydantic import BaseModel, ConfigDict
from typing import Optional, List, Dict, Any

class StudentSummary(BaseModel):
    id: str
    name: str
    email: str
    avatar: str
    lastActive: str = "Recently"
    lesson: str = "Clair de Lune"
    time: str = "2.5 hrs"
    accuracy: str = "90%"
    status: str = "On Track"
    statusColor: str = "var(--status-success)"

class StudentDetailResponse(BaseModel):
    id: str
    name: str
    email: str
    avatar: str
    level: str = "Intermediate"
    joinDate: str = "Recent"
    lastActive: str = "Today"
    stats: Dict[str, Any]

class TeacherDashboardResponse(BaseModel):
    teacher_name: str
    total_students: int
    need_review_count: int
    avg_accuracy: str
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
