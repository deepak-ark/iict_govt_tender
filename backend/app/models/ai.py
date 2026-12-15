from __future__ import annotations

import enum

from sqlalchemy import Enum, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin


class AIJobKind(str, enum.Enum):
    RESUME_EXTRACTION = "resume_extraction"
    PORTFOLIO_GENERATION = "portfolio_generation"
    JOB_EXTRACTION = "job_extraction"
    JOB_MATCHING = "job_matching"


class AIJobStatus(str, enum.Enum):
    QUEUED = "queued"
    PROCESSING = "processing"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


class AIJobRecord(Base, TimestampMixin):
    """Generic ledger for every call made through the AI gateway — the
    'request id / provider / model / status / timestamps' log the
    architecture brief requires for every AI call, regardless of which
    service (resume, portfolio, job) triggered it."""
    __tablename__ = "ai_jobs"

    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[AIJobKind] = mapped_column(Enum(AIJobKind), nullable=False)
    status: Mapped[AIJobStatus] = mapped_column(Enum(AIJobStatus), default=AIJobStatus.QUEUED, nullable=False)
    provider: Mapped[str] = mapped_column(String(40), nullable=False)
    model: Mapped[str] = mapped_column(String(80), nullable=False)
    input_ref: Mapped[str | None] = mapped_column(String(255))   # e.g. resumes.id, job_sources.id
    output_ref: Mapped[str | None] = mapped_column(String(255))  # e.g. resume_extractions.id
    celery_task_id: Mapped[str | None] = mapped_column(String(80))
    error_message: Mapped[str | None] = mapped_column(Text)
    duration_ms: Mapped[int | None] = mapped_column(Integer)


class AIProviderConfig(Base, TimestampMixin):
    """Runtime-editable provider configuration (Super Admin screen), so
    swapping DeepSeek for OpenAI/Claude later is a config change, not a
    code change — enforced through app.services.ai.gateway."""
    __tablename__ = "ai_provider_configs"

    id: Mapped[int] = mapped_column(primary_key=True)
    provider_code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)  # deepseek|openai|claude
    model: Mapped[str] = mapped_column(String(80), nullable=False)
    api_base: Mapped[str | None] = mapped_column(String(255))
    temperature: Mapped[float] = mapped_column(Float, default=0.2, nullable=False)
    max_tokens: Mapped[int] = mapped_column(Integer, default=2048, nullable=False)
    timeout_seconds: Mapped[int] = mapped_column(Integer, default=60, nullable=False)
    is_active: Mapped[bool] = mapped_column(Integer, default=1, nullable=False)


class ExtractionReviewStatus(str, enum.Enum):
    PENDING_REVIEW = "pending_review"
    PARTIALLY_ACCEPTED = "partially_accepted"
    ACCEPTED = "accepted"
    REJECTED = "rejected"


class ResumeExtraction(Base, TimestampMixin):
    """One row per resume upload. Stores the raw AI-extracted JSON and the
    diff against the student's existing profile; the student accepts or
    rejects each field individually — the AI never writes directly."""
    __tablename__ = "resume_extractions"

    id: Mapped[int] = mapped_column(primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("student_profiles.id", ondelete="CASCADE"), nullable=False)
    resume_id: Mapped[int] = mapped_column(ForeignKey("resumes.id", ondelete="CASCADE"), nullable=False)
    ai_job_id: Mapped[int | None] = mapped_column(ForeignKey("ai_jobs.id"), nullable=True)
    extracted_json: Mapped[str] = mapped_column(Text, nullable=False)  # structured extraction, incl. confidences
    diff_json: Mapped[str | None] = mapped_column(Text)  # computed field-level diff vs current profile
    status: Mapped[ExtractionReviewStatus] = mapped_column(
        Enum(ExtractionReviewStatus), default=ExtractionReviewStatus.PENDING_REVIEW, nullable=False
    )
    reviewed_at: Mapped["str | None"] = mapped_column(String(40))


class PortfolioStatus(str, enum.Enum):
    NOT_GENERATED = "not_generated"
    GENERATING = "generating"
    GENERATED = "generated"
    UNDER_REVIEW = "under_review"
    CHANGES_REQUIRED = "changes_required"
    APPROVED = "approved"
    PUBLISHED = "published"


class PortfolioGeneration(Base, TimestampMixin):
    __tablename__ = "portfolio_generations"

    id: Mapped[int] = mapped_column(primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("student_profiles.id", ondelete="CASCADE"), nullable=False)
    template_code: Mapped[str] = mapped_column(String(40), default="student-modern", nullable=False)
    content_json: Mapped[str | None] = mapped_column(Text)  # AI-generated content, rendered through the template
    status: Mapped[PortfolioStatus] = mapped_column(Enum(PortfolioStatus), default=PortfolioStatus.NOT_GENERATED)
    published_url: Mapped[str | None] = mapped_column(String(300))


class JobMatchResult(Base, TimestampMixin):
    """Hybrid match score: deterministic skill-overlap component +
    AI semantic component, stored separately so the score stays explainable."""
    __tablename__ = "job_match_results"

    id: Mapped[int] = mapped_column(primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("student_profiles.id", ondelete="CASCADE"), nullable=False)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False)
    skill_match_score: Mapped[float] = mapped_column(Float, nullable=False)
    semantic_score: Mapped[float | None] = mapped_column(Float)
    final_score: Mapped[float] = mapped_column(Float, nullable=False)
    explanation_json: Mapped[str | None] = mapped_column(Text)
