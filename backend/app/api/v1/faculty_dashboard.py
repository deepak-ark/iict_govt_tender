from collections import OrderedDict

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db, require_permission
from app.core.exceptions import NotFoundError
from app.models.academic import Teacher
from app.models.auth import User
from app.models.student import StudentProfile
from app.models.workflow import ApprovalRequest, ApprovalStatusValue, EntityType
from app.schemas.faculty import FacultyBatchSummary, FacultyDashboardOut, FacultyProgramSummary

router = APIRouter(prefix="/faculty", tags=["faculty"])


@router.get("/dashboard", response_model=FacultyDashboardOut, dependencies=[Depends(require_permission("student.view"))])
def faculty_dashboard(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    teacher = db.query(Teacher).filter(Teacher.user_id == current_user.id).one_or_none()
    if teacher is None:
        raise NotFoundError("Teacher profile for current user")

    batches = teacher.assigned_batches
    batch_ids = [b.id for b in batches]
    students = db.query(StudentProfile).filter(StudentProfile.batch_id.in_(batch_ids or [-1])).all()
    student_count_by_batch: dict[int, int] = {}
    for s in students:
        student_count_by_batch[s.batch_id] = student_count_by_batch.get(s.batch_id, 0) + 1

    assigned_batches = [
        FacultyBatchSummary(
            batch_id=b.id, batch_name=b.name, program_id=b.program_id, program_name=b.program_name,
            student_count=student_count_by_batch.get(b.id, 0),
        )
        for b in batches
    ]

    programs: "OrderedDict[int, FacultyProgramSummary]" = OrderedDict()
    for b in batches:
        if b.program_id not in programs:
            programs[b.program_id] = FacultyProgramSummary(
                program_id=b.program_id, program_name=b.program_name, batch_count=0, student_count=0,
            )
        programs[b.program_id].batch_count += 1
        programs[b.program_id].student_count += student_count_by_batch.get(b.id, 0)

    student_ids = {s.id for s in students}
    requests = db.query(ApprovalRequest).filter(
        ApprovalRequest.entity_type == EntityType.STUDENT_PROFILE,
        ApprovalRequest.entity_id.in_(student_ids or [-1]),
    ).all()
    pending_statuses = {ApprovalStatusValue.SUBMITTED, ApprovalStatusValue.UNDER_REVIEW}

    return FacultyDashboardOut(
        assigned_programs=list(programs.values()),
        assigned_batches=assigned_batches,
        total_students=len(students),
        pending_submissions=sum(1 for r in requests if r.status in pending_statuses),
        approved_submissions=sum(1 for r in requests if r.status == ApprovalStatusValue.APPROVED),
        rejected_submissions=sum(1 for r in requests if r.status == ApprovalStatusValue.REJECTED),
    )
