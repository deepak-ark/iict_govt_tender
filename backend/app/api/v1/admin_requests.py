from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_db, require_permission
from app.core.time import ist_iso
from app.models.academic import Batch, Teacher
from app.models.program import Program
from app.models.student import StudentProfile
from app.models.workflow import ApprovalRequest, ApprovalStatusValue, EntityType
from app.schemas.admin_requests import AdminRequestCountByGroup, AdminRequestOut, AdminRequestSummaryOut

router = APIRouter(prefix="/admin/requests", tags=["admin-requests"])

_PENDING = {ApprovalStatusValue.SUBMITTED, ApprovalStatusValue.UNDER_REVIEW}


def _base_rows(db: Session) -> list[ApprovalRequest]:
    return db.query(ApprovalRequest).filter(ApprovalRequest.entity_type == EntityType.STUDENT_PROFILE).all()


def _context(db: Session):
    students = {s.id: s for s in db.query(StudentProfile).all()}
    programs = {p.id: p for p in db.query(Program).all()}
    batches = {b.id: b for b in db.query(Batch).all()}
    teachers = {t.id: t for t in db.query(Teacher).all()}
    return students, programs, batches, teachers


def _faculty_name(batch: Batch | None, teachers: dict) -> str | None:
    if batch is None or batch.current_teacher_id is None:
        return None
    teacher = teachers.get(batch.current_teacher_id)
    return teacher.user.full_name if teacher and teacher.user else None


@router.get("", response_model=list[AdminRequestOut], dependencies=[Depends(require_permission("reports.view"))])
def list_admin_requests(
    program_id: int | None = None, batch_id: int | None = None, student_id: int | None = None,
    faculty_id: int | None = None, status: str | None = None, q: str | None = None,
    db: Session = Depends(get_db),
):
    students, programs, batches, teachers = _context(db)
    rows = _base_rows(db)

    out = []
    for r in rows:
        student = students.get(r.entity_id)
        if student is None:
            continue
        batch = batches.get(student.batch_id) if student.batch_id else None
        program = programs.get(student.program_id) if student.program_id else None

        if program_id and student.program_id != program_id:
            continue
        if batch_id and student.batch_id != batch_id:
            continue
        if student_id and student.id != student_id:
            continue
        if faculty_id and (batch is None or batch.current_teacher_id != faculty_id):
            continue
        if status and r.status.value != status:
            continue
        student_name = f"{student.first_name} {student.last_name}"
        if q and q.strip().lower() not in student_name.lower():
            continue

        out.append(AdminRequestOut(
            id=r.id, student_id=student.id, student_name=student_name,
            program_id=program.id if program else None, program_name=program.name if program else None,
            batch_id=batch.id if batch else None, batch_name=batch.name if batch else None,
            request_type="Profile Submission", status=r.status.value,
            submitted_at=r.submitted_at, reviewed_at=r.reviewed_at,
            assigned_faculty_name=_faculty_name(batch, teachers),
            remarks=r.comments or ("Completed" if r.status == ApprovalStatusValue.APPROVED else None),
            updated_at=ist_iso(r.updated_at),
        ))

    out.sort(key=lambda x: x.submitted_at, reverse=True)
    return out


@router.get("/summary", response_model=AdminRequestSummaryOut, dependencies=[Depends(require_permission("reports.view"))])
def admin_requests_summary(db: Session = Depends(get_db)):
    students, programs, batches, teachers = _context(db)
    rows = _base_rows(db)

    by_program: dict[str, int] = {}
    by_batch: dict[str, int] = {}
    by_faculty: dict[str, int] = {}
    pending = approved = rejected = 0

    for r in rows:
        student = students.get(r.entity_id)
        if student is None:
            continue
        if r.status in _PENDING:
            pending += 1
        elif r.status == ApprovalStatusValue.APPROVED:
            approved += 1
        elif r.status == ApprovalStatusValue.REJECTED:
            rejected += 1

        program = programs.get(student.program_id) if student.program_id else None
        batch = batches.get(student.batch_id) if student.batch_id else None
        if program:
            by_program[program.name] = by_program.get(program.name, 0) + 1
        if batch:
            by_batch[batch.name] = by_batch.get(batch.name, 0) + 1
        faculty_name = _faculty_name(batch, teachers)
        if faculty_name:
            by_faculty[faculty_name] = by_faculty.get(faculty_name, 0) + 1

    return AdminRequestSummaryOut(
        total_requests=len(rows), pending_requests=pending, approved_requests=approved, rejected_requests=rejected,
        by_program=[AdminRequestCountByGroup(label=k, count=v) for k, v in sorted(by_program.items())],
        by_batch=[AdminRequestCountByGroup(label=k, count=v) for k, v in sorted(by_batch.items())],
        by_faculty=[AdminRequestCountByGroup(label=k, count=v) for k, v in sorted(by_faculty.items())],
    )
