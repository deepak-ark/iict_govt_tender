from __future__ import annotations

import enum

from sqlalchemy import Boolean, Enum, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin


class EntityType(str, enum.Enum):
    STUDENT_PROFILE = "student_profile"
    PROJECT = "project"
    CERTIFICATION = "certification"
    PORTFOLIO = "portfolio"
    PLACEMENT_PROFILE = "placement_profile"


class ApprovalStatusValue(str, enum.Enum):
    SUBMITTED = "submitted"
    UNDER_REVIEW = "under_review"
    CHANGES_REQUESTED = "changes_requested"
    APPROVED = "approved"
    REJECTED = "rejected"


class ApprovalRequest(Base, TimestampMixin):
    """One reusable approval engine for every entity that needs sign-off,
    instead of bespoke status columns per module (non-negotiable #11)."""
    __tablename__ = "approval_requests"

    id: Mapped[int] = mapped_column(primary_key=True)
    entity_type: Mapped[EntityType] = mapped_column(Enum(EntityType), nullable=False)
    entity_id: Mapped[int] = mapped_column(nullable=False)
    submitted_by: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    reviewer_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    status: Mapped[ApprovalStatusValue] = mapped_column(
        Enum(ApprovalStatusValue), default=ApprovalStatusValue.SUBMITTED, nullable=False
    )
    comments: Mapped[str | None] = mapped_column(Text)
    submitted_at: Mapped["str"] = mapped_column(String(40), nullable=False)
    reviewed_at: Mapped["str | None"] = mapped_column(String(40))

    history: Mapped[list["ApprovalHistory"]] = relationship(back_populates="request", cascade="all, delete-orphan")


class ApprovalHistory(Base, TimestampMixin):
    __tablename__ = "approval_history"

    id: Mapped[int] = mapped_column(primary_key=True)
    approval_request_id: Mapped[int] = mapped_column(
        ForeignKey("approval_requests.id", ondelete="CASCADE"), nullable=False
    )
    actor_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    from_status: Mapped[str | None] = mapped_column(String(30))
    to_status: Mapped[str] = mapped_column(String(30), nullable=False)
    comments: Mapped[str | None] = mapped_column(Text)

    request: Mapped["ApprovalRequest"] = relationship(back_populates="history")


class NotificationType(str, enum.Enum):
    APPROVAL_DECISION = "approval_decision"
    RESUME_EXTRACTION_READY = "resume_extraction_ready"
    JOB_EXTRACTION_FAILED = "job_extraction_failed"
    SYSTEM = "system"


class Notification(Base, TimestampMixin):
    __tablename__ = "notifications"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    type: Mapped[NotificationType] = mapped_column(Enum(NotificationType), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    body: Mapped[str | None] = mapped_column(Text)
    is_read: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    related_entity_type: Mapped[str | None] = mapped_column(String(40))
    related_entity_id: Mapped[int | None] = mapped_column()
