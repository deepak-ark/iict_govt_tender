from datetime import date

from pydantic import BaseModel, ConfigDict, Field

from app.core.time import ISTDateTime
from app.models.academic import AssignmentAction, BatchStatus


class BatchCreate(BaseModel):
    program_id: int
    name: str = Field(min_length=1, max_length=150)
    code: str = Field(min_length=1, max_length=60)
    year: int
    start_date: date | None = None
    end_date: date | None = None
    capacity: int | None = None


class BatchUpdate(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=150)
    code: str | None = Field(None, min_length=1, max_length=60)
    year: int | None = None
    start_date: date | None = None
    end_date: date | None = None
    capacity: int | None = None
    status: BatchStatus | None = None


class TeacherBrief(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    full_name: str
    email: str


class BatchOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    program_id: int
    program_name: str
    name: str
    code: str
    year: int
    start_date: date | None
    end_date: date | None
    capacity: int | None
    status: BatchStatus
    current_teacher: TeacherBrief | None
    student_count: int = 0  # students enrolled in this batch


class BatchStudentOut(BaseModel):
    """One enrolled student in a batch's roster."""
    id: int
    student_code: str
    full_name: str
    email: str | None = None
    phone: str | None = None
    city: str | None = None
    approval_status: str


class TeacherAssignedBatchOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    code: str
    status: BatchStatus
    program_id: int
    program_name: str


class TeacherOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    full_name: str
    email: str
    employee_code: str | None
    department: str | None
    faculty_type: str = "permanent"
    assigned_batches: list[TeacherAssignedBatchOut] = []


class AssignBatchRequest(BaseModel):
    teacher_id: int
    batch_id: int


class ReassignBatchRequest(BaseModel):
    batch_id: int
    new_teacher_id: int


class AssignmentLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    batch_id: int
    batch_name: str
    program_name: str
    teacher_id: int | None
    teacher_name: str | None
    previous_teacher_id: int | None
    previous_teacher_name: str | None
    action: AssignmentAction
    performed_by_user_id: int
    performed_by_name: str
    created_at: ISTDateTime
