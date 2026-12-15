from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class UserCreate(BaseModel):
    first_name: str = Field(min_length=1, max_length=80)
    last_name: str = Field(min_length=1, max_length=80)
    email: EmailStr
    phone: str = Field(min_length=1, max_length=20)
    role_code: str = Field(description="student | teacher | tpa")
    # Mandatory when role_code == "student"; ignored otherwise.
    program_id: int | None = None
    batch_id: int | None = None
    # Students: the Student ID the admin assigns. Left out, one is generated.
    student_code: str | None = Field(None, max_length=40)
    # Faculty only: Permanent or Guest (Permanent when left out).
    faculty_type: Literal["permanent", "guest"] | None = None


class UserUpdate(BaseModel):
    """Only the fields sent are changed. Role can't be changed here."""
    first_name: str | None = Field(None, min_length=1, max_length=80)
    last_name: str | None = Field(None, min_length=1, max_length=80)
    email: EmailStr | None = None
    phone: str | None = Field(None, min_length=1, max_length=20)
    is_active: bool | None = None
    # Students only: moving a student to another programme / batch.
    program_id: int | None = None
    batch_id: int | None = None
    student_code: str | None = Field(None, min_length=1, max_length=40)
    # Faculty only.
    faculty_type: Literal["permanent", "guest"] | None = None


class ManagedUserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    first_name: str
    last_name: str
    email: str
    phone: str | None
    role_code: str
    is_active: bool
    created_at: str | None = None
    program_id: int | None = None
    batch_id: int | None = None
    student_code: str | None = None
    faculty_type: str | None = None  # faculty accounts: permanent | guest


class UserCreateResponse(BaseModel):
    user: ManagedUserOut
    welcome_email_sent: bool
    # Always returned (not just on email failure) — the admin who just
    # created this account can see it regardless of whether the email also
    # went out, so they can hand it over directly if that's easier.
    temporary_password: str


class PasswordResetResponse(BaseModel):
    email_sent: bool
    temporary_password: str
