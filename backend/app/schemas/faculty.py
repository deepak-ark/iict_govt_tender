from pydantic import BaseModel


class FacultyBatchSummary(BaseModel):
    batch_id: int
    batch_name: str
    program_id: int
    program_name: str
    student_count: int


class FacultyProgramSummary(BaseModel):
    program_id: int
    program_name: str
    batch_count: int
    student_count: int


class FacultyDashboardOut(BaseModel):
    assigned_programs: list[FacultyProgramSummary]
    assigned_batches: list[FacultyBatchSummary]
    total_students: int
    pending_submissions: int
    approved_submissions: int
    rejected_submissions: int
