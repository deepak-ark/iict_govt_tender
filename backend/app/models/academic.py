from __future__ import annotations

import enum

from sqlalchemy import Date, Enum, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin


class BatchStatus(str, enum.Enum):
    ACTIVE = "active"
    INACTIVE = "inactive"
    ARCHIVED = "archived"


class AssignmentAction(str, enum.Enum):
    ASSIGNED = "assigned"
    REASSIGNED = "reassigned"
    UNASSIGNED = "unassigned"


class Teacher(Base, TimestampMixin):
    __tablename__ = "teachers"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    employee_code: Mapped[str | None] = mapped_column(String(40))
    department: Mapped[str | None] = mapped_column(String(120))
    # "permanent" or "guest" - shown on the faculty lists so the two are easy to tell apart and filter.
    faculty_type: Mapped[str] = mapped_column(String(20), default="permanent", server_default="permanent", nullable=False)

    user: Mapped["User"] = relationship()  # noqa: F821
    # One row per currently-assigned batch — see Batch.current_teacher_id.
    # A teacher can hold many of these across many programs at once; nothing
    # here limits that (requirement: "a teacher can be assigned to multiple
    # programs/batches"). What's structurally impossible is a batch pointing
    # at two teachers, because that pointer is a single column on Batch.
    assigned_batches: Mapped[list["Batch"]] = relationship(
        back_populates="current_teacher", foreign_keys="Batch.current_teacher_id"
    )

    @property
    def full_name(self) -> str:
        return self.user.full_name if self.user else ""

    @property
    def email(self) -> str:
        return self.user.email if self.user else ""


class Batch(Base, TimestampMixin):
    __tablename__ = "batches"
    __table_args__ = (UniqueConstraint("program_id", "code", name="uq_batch_code_per_program"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    program_id: Mapped[int] = mapped_column(ForeignKey("programs.id", ondelete="CASCADE"), nullable=False)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    code: Mapped[str] = mapped_column(String(60), nullable=False)  # e.g. IICT-3D-2026-01
    year: Mapped[int] = mapped_column(Integer, nullable=False)
    capacity: Mapped[int | None] = mapped_column(Integer)
    start_date: Mapped["Date | None"] = mapped_column(Date)
    end_date: Mapped["Date | None"] = mapped_column(Date)
    status: Mapped[BatchStatus] = mapped_column(Enum(BatchStatus), default=BatchStatus.ACTIVE, nullable=False)

    # The one-teacher-per-batch rule, enforced by construction: this is a
    # single nullable FK column, so a batch can never reference more than
    # one teacher at a time — there is no join-table row to duplicate, and
    # therefore no "two active rows for the same batch" state to guard
    # against. Reassigning overwrites this column and appends a
    # BatchAssignmentLog row instead of leaving a stale second reference.
    current_teacher_id: Mapped[int | None] = mapped_column(ForeignKey("teachers.id", ondelete="SET NULL"), nullable=True)

    program: Mapped["Program"] = relationship()  # noqa: F821
    current_teacher: Mapped["Teacher | None"] = relationship(
        back_populates="assigned_batches", foreign_keys=[current_teacher_id]
    )
    assignment_logs: Mapped[list["BatchAssignmentLog"]] = relationship(
        back_populates="batch", cascade="all, delete-orphan", foreign_keys="BatchAssignmentLog.batch_id"
    )

    @property
    def program_name(self) -> str:
        return self.program.name if self.program else ""


class BatchAssignmentLog(Base, TimestampMixin):
    """Append-only audit trail for every assign/reassign/unassign action —
    requirement #6 ("maintain the assignment history for audit purposes").
    Never updated in place; a reassignment adds a new row, it never edits
    the row that recorded the previous assignment."""
    __tablename__ = "batch_assignment_logs"

    id: Mapped[int] = mapped_column(primary_key=True)
    batch_id: Mapped[int] = mapped_column(ForeignKey("batches.id", ondelete="CASCADE"), nullable=False)
    teacher_id: Mapped[int | None] = mapped_column(ForeignKey("teachers.id", ondelete="SET NULL"), nullable=True)
    previous_teacher_id: Mapped[int | None] = mapped_column(ForeignKey("teachers.id", ondelete="SET NULL"), nullable=True)
    action: Mapped[AssignmentAction] = mapped_column(Enum(AssignmentAction), nullable=False)
    performed_by_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)

    batch: Mapped["Batch"] = relationship(back_populates="assignment_logs", foreign_keys=[batch_id])
    teacher: Mapped["Teacher | None"] = relationship(foreign_keys=[teacher_id])
    previous_teacher: Mapped["Teacher | None"] = relationship(foreign_keys=[previous_teacher_id])
    performed_by: Mapped["User"] = relationship(foreign_keys=[performed_by_user_id])  # noqa: F821

    @property
    def batch_name(self) -> str:
        return self.batch.name if self.batch else ""

    @property
    def program_name(self) -> str:
        return self.batch.program_name if self.batch else ""

    @property
    def teacher_name(self) -> str | None:
        return self.teacher.full_name if self.teacher else None

    @property
    def previous_teacher_name(self) -> str | None:
        return self.previous_teacher.full_name if self.previous_teacher else None

    @property
    def performed_by_name(self) -> str:
        return self.performed_by.full_name if self.performed_by else ""
