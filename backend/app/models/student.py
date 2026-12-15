from __future__ import annotations

import enum

from sqlalchemy import (
    Boolean, Date, Enum, ForeignKey, Integer, String, Text, UniqueConstraint
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin


class Gender(str, enum.Enum):
    FEMALE = "female"
    MALE = "male"
    NON_BINARY = "non_binary"
    UNDISCLOSED = "undisclosed"


class ApprovalStatus(str, enum.Enum):
    DRAFT = "draft"
    SUBMITTED = "submitted"
    UNDER_REVIEW = "under_review"
    CHANGES_REQUESTED = "changes_requested"
    APPROVED = "approved"
    REJECTED = "rejected"


class ProficiencyLevel(str, enum.Enum):
    BEGINNER = "beginner"
    INTERMEDIATE = "intermediate"
    ADVANCED = "advanced"
    EXPERT = "expert"


class SkillKind(str, enum.Enum):
    SOFTWARE = "software"        # Software & Knowledge Level step
    PROFESSIONAL_SOFT = "soft"   # Professional & Soft Skills step


class StudentProfile(Base, TimestampMixin):
    __tablename__ = "student_profiles"
    __table_args__ = (UniqueConstraint("student_code", name="uq_student_code"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)

    # Roster identity (matched by student_code on Excel import for auto-fill)
    student_code: Mapped[str] = mapped_column(String(40), nullable=False)  # e.g. IICT2024-UG89
    program_id: Mapped[int | None] = mapped_column(ForeignKey("programs.id"), nullable=True)
    batch_id: Mapped[int | None] = mapped_column(ForeignKey("batches.id"), nullable=True)

    # Section 1 — Personal information
    first_name: Mapped[str] = mapped_column(String(80), nullable=False)
    last_name: Mapped[str] = mapped_column(String(80), nullable=False)
    gender: Mapped[Gender | None] = mapped_column(Enum(Gender))
    year_of_passing: Mapped[int | None] = mapped_column(Integer)
    passing_month: Mapped[int | None] = mapped_column(Integer)  # 1-12, pairs with year_of_passing
    city: Mapped[str | None] = mapped_column(String(100))
    state: Mapped[str | None] = mapped_column(String(100))
    country: Mapped[str | None] = mapped_column(String(100))
    profile_photo_asset_id: Mapped[int | None] = mapped_column(ForeignKey("file_assets.id"))
    profile_photo: Mapped["FileAsset | None"] = relationship(foreign_keys=[profile_photo_asset_id])  # noqa: F821

    # Section 2 — Contact & professional links
    phone: Mapped[str | None] = mapped_column(String(20))
    professional_email: Mapped[str | None] = mapped_column(String(190))
    linkedin_url: Mapped[str | None] = mapped_column(String(300))
    # Set once the student completes "Sign in with LinkedIn" (OAuth identity
    # check) — LinkedIn's self-serve OIDC product proves *who* they are but
    # never hands back their profile URL, so this is a verification badge,
    # not a substitute for the linkedin_url field above.
    linkedin_verified_at: Mapped["str | None"] = mapped_column(String(40))
    portfolio_url: Mapped[str | None] = mapped_column(String(300))
    github_url: Mapped[str | None] = mapped_column(String(300))
    youtube_url: Mapped[str | None] = mapped_column(String(300))
    artstation_url: Mapped[str | None] = mapped_column(String(300))
    behance_url: Mapped[str | None] = mapped_column(String(300))

    # Section 4 — Professional summary (character-capped: see MAX_SUMMARY_CHARS)
    professional_summary: Mapped[str | None] = mapped_column(String(600))

    # Workflow
    approval_status: Mapped[ApprovalStatus] = mapped_column(
        Enum(ApprovalStatus), default=ApprovalStatus.DRAFT, nullable=False
    )
    submitted_at: Mapped["str | None"] = mapped_column(String(40))

    program: Mapped["Program | None"] = relationship()  # noqa: F821
    batch: Mapped["Batch | None"] = relationship()  # noqa: F821
    education: Mapped[list["StudentEducation"]] = relationship(back_populates="student", cascade="all, delete-orphan")
    professional_profile: Mapped["ProfessionalProfile | None"] = relationship(
        back_populates="student", cascade="all, delete-orphan", uselist=False
    )
    skills: Mapped[list["StudentSkill"]] = relationship(back_populates="student", cascade="all, delete-orphan")
    projects: Mapped[list["StudentProject"]] = relationship(back_populates="student", cascade="all, delete-orphan")
    experience: Mapped[list["StudentExperience"]] = relationship(back_populates="student", cascade="all, delete-orphan")
    certifications: Mapped[list["Certification"]] = relationship(back_populates="student", cascade="all, delete-orphan")
    awards: Mapped[list["StudentAward"]] = relationship(back_populates="student", cascade="all, delete-orphan")
    placement_preference: Mapped["PlacementPreference | None"] = relationship(
        back_populates="student", cascade="all, delete-orphan", uselist=False
    )
    resumes: Mapped[list["Resume"]] = relationship(back_populates="student", cascade="all, delete-orphan")
    declaration_acceptances: Mapped[list["StudentDeclarationAcceptance"]] = relationship(
        back_populates="student", cascade="all, delete-orphan"
    )


class StudentEducation(Base, TimestampMixin):
    """Repeatable. Every entry is kept; the CV output only ever renders the
    latest two (display rule enforced in the resume-render service, not here)."""
    __tablename__ = "student_education"

    id: Mapped[int] = mapped_column(primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("student_profiles.id", ondelete="CASCADE"), nullable=False)
    qualification: Mapped[str] = mapped_column(String(120), nullable=False)  # 10th/12th/Diploma/Grad/PG
    stream: Mapped[str | None] = mapped_column(String(150))
    institution: Mapped[str | None] = mapped_column(String(200))
    university_or_board: Mapped[str | None] = mapped_column(String(200))
    completion_month: Mapped[str | None] = mapped_column(String(7))  # YYYY-MM
    grade: Mapped[str | None] = mapped_column(String(30))
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    student: Mapped["StudentProfile"] = relationship(back_populates="education")


class ProfessionalProfile(Base, TimestampMixin):
    __tablename__ = "professional_profiles"

    id: Mapped[int] = mapped_column(primary_key=True)
    student_id: Mapped[int] = mapped_column(
        ForeignKey("student_profiles.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    employment_status: Mapped[str | None] = mapped_column(String(60))  # student/fresher/employed
    experience_level: Mapped[str | None] = mapped_column(String(60))
    total_experience_years: Mapped[float | None] = mapped_column()
    current_organization: Mapped[str | None] = mapped_column(String(150))
    current_designation: Mapped[str | None] = mapped_column(String(150))
    career_summary: Mapped[str | None] = mapped_column(String(600))

    student: Mapped["StudentProfile"] = relationship(back_populates="professional_profile")


class StudentSkill(Base, TimestampMixin):
    __tablename__ = "student_skills"
    __table_args__ = (UniqueConstraint("student_id", "skill_id", "kind", name="uq_student_skill"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("student_profiles.id", ondelete="CASCADE"), nullable=False)
    skill_id: Mapped[int | None] = mapped_column(ForeignKey("skills.id"), nullable=True)
    custom_name: Mapped[str | None] = mapped_column(String(120))  # student-typed, not yet in master list
    kind: Mapped[SkillKind] = mapped_column(Enum(SkillKind), nullable=False)
    proficiency: Mapped[ProficiencyLevel] = mapped_column(Enum(ProficiencyLevel), default=ProficiencyLevel.BEGINNER)
    is_primary: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    source: Mapped[str] = mapped_column(String(20), default="manual", nullable=False)  # manual | resume_ai

    student: Mapped["StudentProfile"] = relationship(back_populates="skills")
    skill: Mapped["Skill | None"] = relationship()  # noqa: F821

    @property
    def name(self) -> str | None:
        """What to show: the student's own wording, else the master skill's name."""
        return self.custom_name or (self.skill.name if self.skill else None)


class StudentProject(Base, TimestampMixin):
    """Students pick from the program's curriculum-fixed project list
    (program_projects) and attach their own link/description. Only the
    latest two show in the generated CV (display rule)."""
    __tablename__ = "student_projects"

    id: Mapped[int] = mapped_column(primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("student_profiles.id", ondelete="CASCADE"), nullable=False)
    program_project_id: Mapped[int | None] = mapped_column(ForeignKey("program_projects.id"), nullable=True)
    title_override: Mapped[str | None] = mapped_column(String(200))  # only used if not curriculum-listed
    description: Mapped[str | None] = mapped_column(String(500))
    tools: Mapped[str | None] = mapped_column(String(255))
    project_url: Mapped[str | None] = mapped_column(String(300))
    project_type: Mapped[str | None] = mapped_column(String(40))  # Academic / Industry / Personal / ...
    role: Mapped[str | None] = mapped_column(String(100))         # the student's part, e.g. "Developer"
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    student: Mapped["StudentProfile"] = relationship(back_populates="projects")
    program_project: Mapped["ProgramProject | None"] = relationship()  # noqa: F821
    skills: Mapped[list["ProjectSkill"]] = relationship(back_populates="project", cascade="all, delete-orphan")

    @property
    def title(self) -> str | None:
        """The student's own title, else the curriculum project's."""
        return self.title_override or (self.program_project.title if self.program_project else None)


class ProjectSkill(Base):
    __tablename__ = "project_skills"
    __table_args__ = (UniqueConstraint("project_id", "skill_id", name="uq_project_skill"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("student_projects.id", ondelete="CASCADE"), nullable=False)
    skill_id: Mapped[int] = mapped_column(ForeignKey("skills.id", ondelete="CASCADE"), nullable=False)

    project: Mapped["StudentProject"] = relationship(back_populates="skills")
    skill: Mapped["Skill"] = relationship()  # noqa: F821


class StudentExperience(Base, TimestampMixin):
    __tablename__ = "student_experience"

    id: Mapped[int] = mapped_column(primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("student_profiles.id", ondelete="CASCADE"), nullable=False)
    title: Mapped[str] = mapped_column(String(150), nullable=False)
    organization: Mapped[str] = mapped_column(String(150), nullable=False)
    employment_type: Mapped[str | None] = mapped_column(String(40))  # internship/full-time
    start_month: Mapped[str | None] = mapped_column(String(7))
    end_month: Mapped[str | None] = mapped_column(String(7))
    is_current: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)  # "Currently working here"
    description: Mapped[str | None] = mapped_column(String(1000))
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    # Supporting document (offer / experience / internship letter), uploaded separately.
    proof_asset_id: Mapped[int | None] = mapped_column(ForeignKey("file_assets.id"))

    student: Mapped["StudentProfile"] = relationship(back_populates="experience")
    proof_asset: Mapped["FileAsset | None"] = relationship()

    @property
    def proof_filename(self) -> str | None:
        return self.proof_asset.filename if self.proof_asset else None


class Certification(Base, TimestampMixin):
    __tablename__ = "certifications"

    id: Mapped[int] = mapped_column(primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("student_profiles.id", ondelete="CASCADE"), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    issuing_organization: Mapped[str | None] = mapped_column(String(200))
    credential_id: Mapped[str | None] = mapped_column(String(120))
    issue_date: Mapped["Date | None"] = mapped_column(Date)
    expiry_date: Mapped["Date | None"] = mapped_column(Date)
    credential_url: Mapped[str | None] = mapped_column(String(300))
    proof_asset_id: Mapped[int | None] = mapped_column(ForeignKey("file_assets.id"))

    student: Mapped["StudentProfile"] = relationship(back_populates="certifications")
    proof_asset: Mapped["FileAsset | None"] = relationship()

    @property
    def proof_filename(self) -> str | None:
        return self.proof_asset.filename if self.proof_asset else None


class StudentAward(Base, TimestampMixin):
    __tablename__ = "student_awards"

    id: Mapped[int] = mapped_column(primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("student_profiles.id", ondelete="CASCADE"), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    issuer: Mapped[str | None] = mapped_column(String(200))
    award_date: Mapped["Date | None"] = mapped_column(Date)
    description: Mapped[str | None] = mapped_column(String(400))
    proof_asset_id: Mapped[int | None] = mapped_column(ForeignKey("file_assets.id"))

    student: Mapped["StudentProfile"] = relationship(back_populates="awards")
    proof_asset: Mapped["FileAsset | None"] = relationship()

    @property
    def proof_filename(self) -> str | None:
        return self.proof_asset.filename if self.proof_asset else None


class PlacementPreference(Base, TimestampMixin):
    """Placement logistics preferences, plus the student's prioritised target roles:
    role_priority_1-3 are picked from the programme's Career Opportunities (see
    services/career_roles.py), in the order the student clicked them."""
    __tablename__ = "placement_preferences"

    id: Mapped[int] = mapped_column(primary_key=True)
    student_id: Mapped[int] = mapped_column(
        ForeignKey("student_profiles.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    role_priority_1: Mapped[str | None] = mapped_column(String(150))
    role_priority_2: Mapped[str | None] = mapped_column(String(150))
    role_priority_3: Mapped[str | None] = mapped_column(String(150))
    preferred_locations: Mapped[str | None] = mapped_column(String(255))
    work_mode: Mapped[str | None] = mapped_column(String(40))  # office/hybrid/remote
    employment_type: Mapped[str | None] = mapped_column(String(40))
    expected_salary: Mapped[str | None] = mapped_column(String(60))
    willing_to_relocate: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    notice_period: Mapped[str | None] = mapped_column(String(60))
    open_to_internship: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    open_to_full_time: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    student: Mapped["StudentProfile"] = relationship(back_populates="placement_preference")


class Resume(Base, TimestampMixin):
    __tablename__ = "resumes"

    id: Mapped[int] = mapped_column(primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("student_profiles.id", ondelete="CASCADE"), nullable=False)
    file_asset_id: Mapped[int] = mapped_column(ForeignKey("file_assets.id"), nullable=False)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    template_code: Mapped[str] = mapped_column(String(40), default="modern-sans", nullable=False)

    student: Mapped["StudentProfile"] = relationship(back_populates="resumes")


class GeneratedResumeKind(str, enum.Enum):
    PDF = "pdf"
    WEBSITE = "website"


class GeneratedResume(Base, TimestampMixin):
    """The student-facing output of the resume builder (distinct from
    `Resume`, which is an *uploaded* file used only for AI auto-fill).
    `kind` picks the two deliverables from the spec: a downloadable
    ATS-friendly one-page PDF, or a standalone one-page HTML site served
    straight from `/media` (public, shareable) since the FileAsset it points
    at is saved under a public-facing storage subdir either way."""
    __tablename__ = "generated_resumes"

    id: Mapped[int] = mapped_column(primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("student_profiles.id", ondelete="CASCADE"), nullable=False)
    kind: Mapped[GeneratedResumeKind] = mapped_column(Enum(GeneratedResumeKind), nullable=False)
    template_code: Mapped[str] = mapped_column(String(40), nullable=False)
    file_asset_id: Mapped[int] = mapped_column(ForeignKey("file_assets.id"), nullable=False)
    # PDFs only: an HTML snapshot of exactly what went into the PDF (same template,
    # same one-page trimming), shown in the preview popup so what the student reviews
    # is what they download.
    preview_asset_id: Mapped[int | None] = mapped_column(ForeignKey("file_assets.id"), nullable=True)

    student: Mapped["StudentProfile"] = relationship()
    file_asset: Mapped["FileAsset"] = relationship(foreign_keys=[file_asset_id])
    preview_asset: Mapped["FileAsset | None"] = relationship(foreign_keys=[preview_asset_id])


class StudentDeclarationAcceptance(Base, TimestampMixin):
    __tablename__ = "student_declaration_acceptance"
    __table_args__ = (UniqueConstraint("student_id", "declaration_line_id", name="uq_student_declaration"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("student_profiles.id", ondelete="CASCADE"), nullable=False)
    declaration_line_id: Mapped[int] = mapped_column(
        ForeignKey("program_declaration_lines.id", ondelete="CASCADE"), nullable=False
    )
    accepted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    student: Mapped["StudentProfile"] = relationship(back_populates="declaration_acceptances")
    declaration_line: Mapped["ProgramDeclarationLine"] = relationship()  # noqa: F821


# Character caps enforced at the schema layer (API) so the generated CV keeps
# to one A4 page — the client's explicit "one page, mechanically" requirement.
MAX_SUMMARY_CHARS = 600
MAX_EXPERIENCE_DESC_CHARS = 1000
MAX_PROJECT_DESC_CHARS = 500
MAX_AWARD_DESC_CHARS = 400

# Only the latest N entries of these repeatable sections render in the
# generated CV, even though every entry is retained in the profile.
CV_LATEST_EDUCATION_COUNT = 2
CV_LATEST_PROJECTS_COUNT = 2
CV_LATEST_EXPERIENCE_COUNT = 2
