"""Admin module: Program → Batch → Teacher Assignment.

The one-teacher-per-batch rule is enforced structurally by the data model
(Batch.current_teacher_id is a single column — see app/models/academic.py),
not just by a check here. The checks in this file exist so a violation is
reported with a clear message before it's attempted, not to be the only
thing standing between the database and a duplicate assignment.
"""
from fastapi import APIRouter, Depends
from sqlalchemy import func
from sqlalchemy.orm import Session, selectinload

from app.api.deps import get_current_user, get_db, require_permission
from app.core.exceptions import ConflictError, NotFoundError, ValidationAppError
from app.models.academic import AssignmentAction, Batch, BatchAssignmentLog, BatchStatus, Teacher
from app.models.auth import User
from app.models.program import Program
from app.models.student import StudentProfile
from app.schemas.academic import (
    AssignBatchRequest, AssignmentLogOut, BatchCreate, BatchOut, BatchStudentOut, BatchUpdate,
    ReassignBatchRequest, TeacherOut,
)

router = APIRouter(tags=["academic"])

_BATCH_OPTIONS = [
    selectinload(Batch.program),
    selectinload(Batch.current_teacher).selectinload(Teacher.user),
]


def _with_student_counts(db: Session, batches: list[Batch]) -> list[Batch]:
    """Attaches `student_count` (students whose batch_id is this batch) to each batch."""
    ids = [b.id for b in batches]
    counts = dict(
        db.query(StudentProfile.batch_id, func.count(StudentProfile.id))
        .filter(StudentProfile.batch_id.in_(ids)).group_by(StudentProfile.batch_id).all()
    ) if ids else {}
    for batch in batches:
        batch.student_count = counts.get(batch.id, 0)
    return batches


def _get_batch_or_404(db: Session, batch_id: int) -> Batch:
    batch = db.query(Batch).options(*_BATCH_OPTIONS).filter(Batch.id == batch_id).one_or_none()
    if batch is None:
        raise NotFoundError("Batch", batch_id)
    _with_student_counts(db, [batch])
    return batch


# ---- Batch Management ----

@router.get("/batches", response_model=list[BatchOut])
def list_batches(program_id: int | None = None, status: BatchStatus | None = None, db: Session = Depends(get_db)):
    query = db.query(Batch).options(*_BATCH_OPTIONS)
    if program_id:
        query = query.filter(Batch.program_id == program_id)
    if status:
        query = query.filter(Batch.status == status)
    return _with_student_counts(db, query.order_by(Batch.year.desc(), Batch.name).all())


@router.get(
    "/batches/{batch_id}/students", response_model=list[BatchStudentOut],
    dependencies=[Depends(require_permission("student.view"))],
)
def list_batch_students(batch_id: int, db: Session = Depends(get_db)):
    """The full roster of a batch — backs the clickable Student Count on the Batches grid."""
    if db.get(Batch, batch_id) is None:
        raise NotFoundError("Batch", batch_id)
    rows = (
        db.query(StudentProfile, User.email)
        .join(User, User.id == StudentProfile.user_id)
        .filter(StudentProfile.batch_id == batch_id)
        .order_by(StudentProfile.first_name, StudentProfile.last_name).all()
    )
    return [
        BatchStudentOut(
            id=s.id, student_code=s.student_code, full_name=f"{s.first_name} {s.last_name}".strip(),
            email=email, phone=s.phone, city=s.city,
            approval_status=s.approval_status.value if hasattr(s.approval_status, "value") else str(s.approval_status),
        )
        for s, email in rows
    ]


@router.get("/batches/{batch_id}", response_model=BatchOut)
def get_batch(batch_id: int, db: Session = Depends(get_db)):
    return _get_batch_or_404(db, batch_id)


@router.post("/batches", response_model=BatchOut, status_code=201, dependencies=[Depends(require_permission("batch.create"))])
def create_batch(payload: BatchCreate, db: Session = Depends(get_db)):
    if db.get(Program, payload.program_id) is None:
        raise ValidationAppError(f"Program {payload.program_id} does not exist.")
    batch = Batch(**payload.model_dump())
    db.add(batch)
    db.commit()
    return _get_batch_or_404(db, batch.id)


@router.patch("/batches/{batch_id}", response_model=BatchOut, dependencies=[Depends(require_permission("batch.update"))])
def update_batch(batch_id: int, payload: BatchUpdate, db: Session = Depends(get_db)):
    batch = db.get(Batch, batch_id)
    if batch is None:
        raise NotFoundError("Batch", batch_id)
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(batch, field, value)
    db.commit()
    return _get_batch_or_404(db, batch_id)


# ---- Teachers ---- 

@router.get("/teachers", response_model=list[TeacherOut], dependencies=[Depends(require_permission("teacher.view"))])
def list_teachers(db: Session = Depends(get_db)):
    return db.query(Teacher).options(
        selectinload(Teacher.user),
        selectinload(Teacher.assigned_batches).selectinload(Batch.program),
    ).all()


# ---- Teacher Assignment ----

@router.post("/batch-assignments", response_model=BatchOut, dependencies=[Depends(require_permission("teacher.assign"))])
def assign_batch(payload: AssignBatchRequest, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Assigns a currently-unassigned batch to a teacher. If the batch is
    already assigned to someone else, this refuses with the exact message
    the spec calls for — reassignment is a deliberate, separately-permissioned
    action (POST /batch-assignments/reassign), not a side effect of this one."""
    batch = db.get(Batch, payload.batch_id)
    if batch is None:
        raise NotFoundError("Batch", payload.batch_id)
    teacher = db.get(Teacher, payload.teacher_id)
    if teacher is None:
        raise NotFoundError("Teacher", payload.teacher_id)

    if batch.current_teacher_id is not None and batch.current_teacher_id != payload.teacher_id:
        current_name = batch.current_teacher.full_name if batch.current_teacher else "another teacher"
        raise ConflictError(
            f"This batch is already assigned to {current_name}. "
            "Please select another batch or reassign the existing batch."
        )
    if batch.current_teacher_id == payload.teacher_id:
        return _get_batch_or_404(db, batch.id)  # idempotent — already exactly this assignment

    batch.current_teacher_id = teacher.id
    db.add(BatchAssignmentLog(
        batch_id=batch.id, teacher_id=teacher.id, previous_teacher_id=None,
        action=AssignmentAction.ASSIGNED, performed_by_user_id=current_user.id,
    ))
    db.commit()
    return _get_batch_or_404(db, batch.id)


@router.post(
    "/batch-assignments/reassign", response_model=BatchOut,
    dependencies=[Depends(require_permission("batch.reassign"))],
)
def reassign_batch(payload: ReassignBatchRequest, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Explicit reassignment — gated behind its own permission per the spec
    ('subject to the required permission'), distinct from a first-time
    assignment. Always logs both the outgoing and incoming teacher."""
    batch = db.get(Batch, payload.batch_id)
    if batch is None:
        raise NotFoundError("Batch", payload.batch_id)
    new_teacher = db.get(Teacher, payload.new_teacher_id)
    if new_teacher is None:
        raise NotFoundError("Teacher", payload.new_teacher_id)

    previous_teacher_id = batch.current_teacher_id
    if previous_teacher_id == payload.new_teacher_id:
        raise ValidationAppError("This batch is already assigned to this teacher.")

    batch.current_teacher_id = new_teacher.id
    db.add(BatchAssignmentLog(
        batch_id=batch.id, teacher_id=new_teacher.id, previous_teacher_id=previous_teacher_id,
        action=AssignmentAction.REASSIGNED, performed_by_user_id=current_user.id,
    ))
    db.commit()
    return _get_batch_or_404(db, batch.id)


@router.delete(
    "/batch-assignments/{batch_id}", response_model=BatchOut,
    dependencies=[Depends(require_permission("teacher.assign"))],
)
def unassign_batch(batch_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    batch = db.get(Batch, batch_id)
    if batch is None:
        raise NotFoundError("Batch", batch_id)
    previous_teacher_id = batch.current_teacher_id
    if previous_teacher_id is None:
        raise ValidationAppError("This batch has no assigned teacher.")

    batch.current_teacher_id = None
    db.add(BatchAssignmentLog(
        batch_id=batch.id, teacher_id=None, previous_teacher_id=previous_teacher_id,
        action=AssignmentAction.UNASSIGNED, performed_by_user_id=current_user.id,
    ))
    db.commit()
    return _get_batch_or_404(db, batch_id)


@router.get(
    "/batch-assignments/log", response_model=list[AssignmentLogOut],
    dependencies=[Depends(require_permission("teacher.view"))],
)
def list_assignment_log(batch_id: int | None = None, teacher_id: int | None = None, db: Session = Depends(get_db)):
    """The audit trail requirement #6 asks for — every assign/reassign/
    unassign action, oldest first per batch, newest overall first."""
    query = db.query(BatchAssignmentLog).options(
        selectinload(BatchAssignmentLog.batch).selectinload(Batch.program),
        selectinload(BatchAssignmentLog.teacher).selectinload(Teacher.user),
        selectinload(BatchAssignmentLog.previous_teacher).selectinload(Teacher.user),
        selectinload(BatchAssignmentLog.performed_by),
    )
    if batch_id:
        query = query.filter(BatchAssignmentLog.batch_id == batch_id)
    if teacher_id:
        query = query.filter(
            (BatchAssignmentLog.teacher_id == teacher_id) | (BatchAssignmentLog.previous_teacher_id == teacher_id)
        )
    return query.order_by(BatchAssignmentLog.id.desc()).all()
