from pydantic import BaseModel, EmailStr, computed_field
from typing import Optional, List
import uuid
from app.core.config import settings
from app.db.course_pilot import PILOT_HREF

class UserBase(BaseModel):
    email: EmailStr
    full_name: str
    
class UserCreate(UserBase):
    password: str

class UserUpdate(BaseModel):
    full_name: Optional[str] = None
    avatar_url: Optional[str] = None
    role: Optional[str] = None

class UserInDBBase(UserBase):
    id: uuid.UUID
    role: str
    auth_provider: str
    avatar_url: Optional[str] = None
    onboarding_completed: bool
    is_active: bool

    class Config:
        from_attributes = True

class User(UserInDBBase):
    pass

class ProfileBase(BaseModel):
    bio: Optional[str] = None
    skill_level: Optional[str] = None
    preferred_instrument: Optional[str] = None
    daily_practice_goal: Optional[int] = None
    preferred_genres: Optional[List[str]] = None
    learning_preferences: Optional[dict] = None

class ProfileUpdate(ProfileBase):
    pass

class Profile(ProfileBase):
    id: uuid.UUID
    user_id: uuid.UUID

    class Config:
        from_attributes = True

class UserWithProfile(User):
    profile: Optional[Profile] = None

    @computed_field(exclude_if=lambda href: href is None)
    @property
    def course_preview(self) -> Optional[str]:
        return PILOT_HREF if self.id in settings.COURSE_PILOT_STUDENT_IDS else None
