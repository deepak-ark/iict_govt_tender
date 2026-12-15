from __future__ import annotations

import enum

from sqlalchemy import BigInteger, Boolean, Enum, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin


class AuditLog(Base, TimestampMixin):
    """Every state-changing action gets a row (non-negotiable #14):
    approvals, publishes, config changes, scheduler edits, logins."""
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(primary_key=True)
    actor_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    action: Mapped[str] = mapped_column(String(80), nullable=False)  # e.g. "program.publish"
    entity_type: Mapped[str | None] = mapped_column(String(60))
    entity_id: Mapped[int | None] = mapped_column()
    metadata_json: Mapped[str | None] = mapped_column(Text)
    ip_address: Mapped[str | None] = mapped_column(String(64))


class SystemConfig(Base, TimestampMixin):
    """Runtime-editable key/value settings — the authoritative source for the
    configurable scheduler (job_extraction.default_cron, timezone, etc.), so
    changing the schedule is an admin API call, never a redeploy."""
    __tablename__ = "configurations"

    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    value: Mapped[str] = mapped_column(String(500), nullable=False)
    description: Mapped[str | None] = mapped_column(String(255))


class FileAsset(Base, TimestampMixin):
    __tablename__ = "file_assets"

    id: Mapped[int] = mapped_column(primary_key=True)
    owner_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    content_type: Mapped[str] = mapped_column(String(120), nullable=False)
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    storage_path: Mapped[str] = mapped_column(String(500), nullable=False)
    checksum_sha256: Mapped[str | None] = mapped_column(String(64))


class RosterImportStatus(str, enum.Enum):
    PROCESSING = "processing"
    COMPLETED = "completed"
    COMPLETED_WITH_ERRORS = "completed_with_errors"
    FAILED = "failed"


class RosterImportBatch(Base, TimestampMixin):
    """Stages the client's Excel roster (student ID, email, program, batch,
    faculty mapping) so profile auto-fill can match by Student ID on login."""
    __tablename__ = "roster_import_batches"

    id: Mapped[int] = mapped_column(primary_key=True)
    uploaded_by: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[RosterImportStatus] = mapped_column(
        Enum(RosterImportStatus), default=RosterImportStatus.PROCESSING, nullable=False
    )
    total_rows: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    matched_rows: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    error_rows: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    error_detail_json: Mapped[str | None] = mapped_column(Text)


class LinkVerificationResult(Base, TimestampMixin):
    """Reachability + sharing-permission check for every link in a submitted
    CV, run before a CV counts as 'client-ready' — a standing TPO/HR/
    placement compliance requirement, not an optional feature."""
    __tablename__ = "link_verification_results"

    id: Mapped[int] = mapped_column(primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("student_profiles.id", ondelete="CASCADE"), nullable=False)
    link_type: Mapped[str] = mapped_column(String(30), nullable=False)  # linkedin/portfolio/github/project/drive
    url: Mapped[str] = mapped_column(String(500), nullable=False)
    is_reachable: Mapped[bool | None] = mapped_column(Boolean)
    has_correct_permissions: Mapped[bool | None] = mapped_column(Boolean)
    http_status: Mapped[int | None] = mapped_column(Integer)
    error_message: Mapped[str | None] = mapped_column(String(300))
    checked_at: Mapped[str] = mapped_column(String(40), nullable=False)
