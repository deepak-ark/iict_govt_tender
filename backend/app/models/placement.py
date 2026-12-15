from __future__ import annotations

import enum

from sqlalchemy import Boolean, Enum, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin


class EmploymentType(str, enum.Enum):
    FULL_TIME = "full_time"
    INTERNSHIP = "internship"
    CONTRACT = "contract"


class ApplicationStatus(str, enum.Enum):
    RECOMMENDED = "recommended"
    VIEWED = "viewed"
    APPLIED = "applied"
    SHORTLISTED = "shortlisted"
    INTERVIEW = "interview"
    SELECTED = "selected"
    REJECTED = "rejected"
    WITHDRAWN = "withdrawn"


class Company(Base, TimestampMixin):
    __tablename__ = "companies"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200), unique=True, nullable=False)
    website: Mapped[str | None] = mapped_column(String(300))
    # Recruiter / HR e-mail for sharing resumes. Entered by the TPO (or found in a posting) and reused for the next opening.
    contact_email: Mapped[str | None] = mapped_column(String(200))
    contact_name: Mapped[str | None] = mapped_column(String(150))
    contact_phone: Mapped[str | None] = mapped_column(String(40))
    # Found automatically from the employer's own website (services/employer_enrichment.py): JSON, status, when.
    enrichment: Mapped[str | None] = mapped_column(Text)
    enrichment_status: Mapped[str | None] = mapped_column(String(20))  # found | none | failed
    enriched_at: Mapped[str | None] = mapped_column(String(40))

    jobs: Mapped[list["Job"]] = relationship(back_populates="company")


class JobSource(Base, TimestampMixin):
    """A configured link (job board search, company careers page, etc.) that
    the scheduled worker scrapes and hands to the AI job-extraction service.
    Scoped to a program so extracted jobs land pre-tagged for matching."""
    __tablename__ = "job_sources"

    id: Mapped[int] = mapped_column(primary_key=True)
    program_id: Mapped[int] = mapped_column(ForeignKey("programs.id", ondelete="CASCADE"), nullable=False)
    label: Mapped[str] = mapped_column(String(150), nullable=False)
    url: Mapped[str] = mapped_column(String(500), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    # Per-source override; NULL falls back to the global default in system_config.
    # Plain 5-field cron ("min hour dom month dow"), validated with croniter.
    cron_override: Mapped[str | None] = mapped_column(String(60), nullable=True)
    last_run_at: Mapped["str | None"] = mapped_column(String(40))
    consecutive_failure_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    program: Mapped["Program"] = relationship()  # noqa: F821
    runs: Mapped[list["ExtractionRun"]] = relationship(back_populates="job_source", cascade="all, delete-orphan")


class Job(Base, TimestampMixin):
    __tablename__ = "jobs"

    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int | None] = mapped_column(ForeignKey("companies.id"), nullable=True)
    job_source_id: Mapped[int | None] = mapped_column(ForeignKey("job_sources.id"), nullable=True)
    program_id: Mapped[int | None] = mapped_column(ForeignKey("programs.id"), nullable=True)

    external_id_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)  # dedup key
    job_title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    location: Mapped[str | None] = mapped_column(String(150))
    work_mode: Mapped[str | None] = mapped_column(String(40))
    employment_type: Mapped[EmploymentType | None] = mapped_column(Enum(EmploymentType))
    experience_required: Mapped[str | None] = mapped_column(String(80))
    salary_min: Mapped[float | None] = mapped_column(Float)
    salary_max: Mapped[float | None] = mapped_column(Float)
    posted_at: Mapped[str | None] = mapped_column(String(80))  # as stated on the source page, e.g. "3 days ago" / a date
    application_url: Mapped[str] = mapped_column(String(500), nullable=False)
    source: Mapped[str] = mapped_column(String(40), default="ai_extraction", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    last_seen_at: Mapped["str | None"] = mapped_column(String(40))
    # AI-suggested opportunities (source == "ai_suggestion"): the programme target role they were generated for,
    # and the kinds of employers that typically hire for it. Not live postings - see services/opportunity_ai.py.
    suggested_role: Mapped[str | None] = mapped_column(String(150), nullable=True)
    typical_employers: Mapped[str | None] = mapped_column(String(400), nullable=True)
    # The programme job target (career role) this opening was found for - set by the AI Job Finder.
    job_target: Mapped[str | None] = mapped_column(String(150), nullable=True)

    company: Mapped["Company | None"] = relationship(back_populates="jobs")
    job_source: Mapped["JobSource | None"] = relationship()
    program: Mapped["Program | None"] = relationship()  # noqa: F821
    skills: Mapped[list["JobSkill"]] = relationship(back_populates="job", cascade="all, delete-orphan")
    # Employers captured for an AI-suggested opening (the companies that typically hire for the role).
    employer_links: Mapped[list["JobEmployer"]] = relationship(cascade="all, delete-orphan")
    applications: Mapped[list["StudentJobApplication"]] = relationship(back_populates="job", cascade="all, delete-orphan")

    @property
    def company_name(self) -> str | None:
        return self.company.name if self.company else None

    @property
    def required_skills(self) -> list[str]:
        return [s.skill_name_raw for s in self.skills if s.is_required]

    @property
    def preferred_skills(self) -> list[str]:
        return [s.skill_name_raw for s in self.skills if not s.is_required]


class JobSkill(Base):
    __tablename__ = "job_skills"

    id: Mapped[int] = mapped_column(primary_key=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False)
    skill_id: Mapped[int | None] = mapped_column(ForeignKey("skills.id"), nullable=True)
    skill_name_raw: Mapped[str] = mapped_column(String(120), nullable=False)  # as extracted, pre-normalization
    is_required: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    importance: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)

    job: Mapped["Job"] = relationship(back_populates="skills")
    skill: Mapped["Skill | None"] = relationship()  # noqa: F821


class StudentJobApplication(Base, TimestampMixin):
    __tablename__ = "student_job_applications"

    id: Mapped[int] = mapped_column(primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("student_profiles.id", ondelete="CASCADE"), nullable=False)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False)
    status: Mapped[ApplicationStatus] = mapped_column(
        Enum(ApplicationStatus), default=ApplicationStatus.RECOMMENDED, nullable=False
    )
    match_score: Mapped[float | None] = mapped_column(Float)
    applied_at: Mapped["str | None"] = mapped_column(String(40))
    remarks: Mapped[str | None] = mapped_column(String(500))

    student: Mapped["StudentProfile"] = relationship()  # noqa: F821
    job: Mapped["Job"] = relationship(back_populates="applications")


class ExtractionRunStatus(str, enum.Enum):
    SUCCESS = "success"
    PARTIAL = "partial"
    FAILED = "failed"
    RUNNING = "running"


class ExtractionTrigger(str, enum.Enum):
    SCHEDULED = "scheduled"
    MANUAL = "manual"
    RETRY = "retry"


class ExtractionRun(Base, TimestampMixin):
    """One row per job-source execution. This IS the job-extraction log the
    client asked for: execution time, source, counts, and errors."""
    __tablename__ = "extraction_runs"

    id: Mapped[int] = mapped_column(primary_key=True)
    job_source_id: Mapped[int] = mapped_column(ForeignKey("job_sources.id", ondelete="CASCADE"), nullable=False)
    trigger: Mapped[ExtractionTrigger] = mapped_column(Enum(ExtractionTrigger), nullable=False)
    status: Mapped[ExtractionRunStatus] = mapped_column(
        Enum(ExtractionRunStatus), default=ExtractionRunStatus.RUNNING, nullable=False
    )
    started_at: Mapped["str"] = mapped_column(String(40), nullable=False)
    finished_at: Mapped["str | None"] = mapped_column(String(40))
    jobs_extracted: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    jobs_new: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    jobs_updated: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    jobs_failed: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text)
    celery_task_id: Mapped[str | None] = mapped_column(String(80))
    retry_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    job_source: Mapped["JobSource"] = relationship(back_populates="runs")


class JobFinderRun(Base, TimestampMixin):
    """One AI Job Finder fetch for one programme (the nightly run or a TPO's "Fetch now")."""
    __tablename__ = "job_finder_runs"

    id: Mapped[int] = mapped_column(primary_key=True)
    program_id: Mapped[int] = mapped_column(ForeignKey("programs.id", ondelete="CASCADE"), nullable=False)
    trigger: Mapped[str] = mapped_column(String(20), nullable=False)  # scheduled | manual
    status: Mapped[str] = mapped_column(String(20), default="running", nullable=False)  # running | success | partial | failed
    started_at: Mapped[str] = mapped_column(String(40), nullable=False)
    finished_at: Mapped[str | None] = mapped_column(String(40))
    providers: Mapped[str | None] = mapped_column(String(200))  # e.g. "adzuna,jooble" or "ai"
    targets_searched: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    jobs_new: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    jobs_updated: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text)


class SubmissionChannel(str, enum.Enum):
    EMAIL = "email"      # resumes e-mailed to the employer's recruiter from the portal
    PORTAL = "portal"    # the TPO applied on the employer's job-portal page and recorded it here
    MANUAL = "manual"    # shared some other way (WhatsApp, referral...) and recorded here


class PlacementSubmission(Base, TimestampMixin):
    """A TPO sharing a group of students' resumes against one job for one programme job target."""
    __tablename__ = "placement_submissions"

    id: Mapped[int] = mapped_column(primary_key=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False)
    program_id: Mapped[int] = mapped_column(ForeignKey("programs.id"), nullable=False)
    job_target: Mapped[str] = mapped_column(String(150), nullable=False)
    channel: Mapped[SubmissionChannel] = mapped_column(Enum(SubmissionChannel), nullable=False)
    employer_email: Mapped[str | None] = mapped_column(String(200))
    subject: Mapped[str | None] = mapped_column(String(250))
    message: Mapped[str | None] = mapped_column(Text)
    submitted_by_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    submitted_at: Mapped[str] = mapped_column(String(40), nullable=False)
    # The employer this went to, as known at the time (kept even if the company record is edited later).
    employer_company_id: Mapped[int | None] = mapped_column(ForeignKey("companies.id", ondelete="SET NULL"), nullable=True)
    employer_name: Mapped[str | None] = mapped_column(String(200))
    employer_domain: Mapped[str | None] = mapped_column(String(200))
    employer_phone: Mapped[str | None] = mapped_column(String(40))
    employer_contact_name: Mapped[str | None] = mapped_column(String(150))
    employer_website: Mapped[str | None] = mapped_column(String(300))
    employer_contact_email: Mapped[str | None] = mapped_column(String(200))
    email_status: Mapped[str] = mapped_column(String(20), default="not_applicable", nullable=False)  # sent | failed | not_applicable
    email_error: Mapped[str | None] = mapped_column(String(300))  # why the e-mail could not be sent (status failed)

    job: Mapped["Job"] = relationship()
    program: Mapped["Program"] = relationship()  # noqa: F821
    submitted_by: Mapped["User"] = relationship()  # noqa: F821
    students: Mapped[list["PlacementSubmissionStudent"]] = relationship(back_populates="submission", cascade="all, delete-orphan")


class PlacementSubmissionStudent(Base, TimestampMixin):
    """One student inside a submission: their status and the employer's response, where known."""
    __tablename__ = "placement_submission_students"
    __table_args__ = (
        UniqueConstraint("submission_id", "student_id", name="uq_submission_student"),
        # A resume is shared once per job opening (the same student can still be shared for other openings).
        UniqueConstraint("job_id", "student_id", name="uq_job_student"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    submission_id: Mapped[int] = mapped_column(ForeignKey("placement_submissions.id", ondelete="CASCADE"), nullable=False)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False)
    student_id: Mapped[int] = mapped_column(ForeignKey("student_profiles.id", ondelete="CASCADE"), nullable=False)
    generated_resume_id: Mapped[int | None] = mapped_column(ForeignKey("generated_resumes.id", ondelete="SET NULL"), nullable=True)
    match_score: Mapped[float | None] = mapped_column(Float)
    status: Mapped[ApplicationStatus] = mapped_column(Enum(ApplicationStatus), default=ApplicationStatus.APPLIED, nullable=False)
    employer_response: Mapped[str | None] = mapped_column(Text)
    responded_at: Mapped["str | None"] = mapped_column(String(40))

    submission: Mapped["PlacementSubmission"] = relationship(back_populates="students")
    student: Mapped["StudentProfile"] = relationship()  # noqa: F821


class JobEmployer(Base):
    """An employer captured for an opening that has no single employer of its own."""
    __tablename__ = "job_employers"
    __table_args__ = (UniqueConstraint("job_id", "company_id", name="uq_job_employer"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"), nullable=False)

    company: Mapped["Company"] = relationship()
