from pydantic import BaseModel


class AdminRequestOut(BaseModel):
    id: int
    student_id: int
    student_name: str
    program_id: int | None
    program_name: str | None
    batch_id: int | None
    batch_name: str | None
    request_type: str
    status: str
    submitted_at: str
    reviewed_at: str | None
    assigned_faculty_name: str | None
    remarks: str | None
    updated_at: str | None


class AdminRequestCountByGroup(BaseModel):
    label: str
    count: int


class AdminRequestSummaryOut(BaseModel):
    total_requests: int
    pending_requests: int
    approved_requests: int
    rejected_requests: int
    by_program: list[AdminRequestCountByGroup]
    by_batch: list[AdminRequestCountByGroup]
    by_faculty: list[AdminRequestCountByGroup]
