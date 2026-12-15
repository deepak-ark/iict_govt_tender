import re
from datetime import date

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models.student import (
    MAX_AWARD_DESC_CHARS, MAX_EXPERIENCE_DESC_CHARS, MAX_PROJECT_DESC_CHARS, MAX_SUMMARY_CHARS,
    ApprovalStatus, Gender, ProficiencyLevel, SkillKind,
)
from app.schemas.resume import GeneratedResumeOut
from app.core.time import today_ist


class StudentProfileUpdate(BaseModel):
    """Section 1 + 2 + 4: personal, contact/links, professional summary.
    Every field is optional so each wizard step can PATCH independently."""
    student_code: str | None = Field(None, min_length=1, max_length=40)
    program_id: int | None = None
    batch_id: int | None = None
    first_name: str | None = Field(None, max_length=80)
    last_name: str | None = Field(None, max_length=80)
    gender: Gender | None = None
    year_of_passing: int | None = Field(None, ge=1950)
    passing_month: int | None = Field(None, ge=1, le=12)
    # The allowed years depend on the student's batch and programme duration,
    # so they're checked in the endpoint (see services/passing_years.py).
    city: str | None = Field(None, max_length=100)
    state: str | None = Field(None, max_length=100)
    country: str | None = Field(None, max_length=100)
    phone: str | None = Field(None, max_length=20)
    professional_email: str | None = Field(None, max_length=190)
    linkedin_url: str | None = Field(None, max_length=300)
    portfolio_url: str | None = Field(None, max_length=300)
    github_url: str | None = Field(None, max_length=300)
    youtube_url: str | None = Field(None, max_length=300)
    artstation_url: str | None = Field(None, max_length=300)
    behance_url: str | None = Field(None, max_length=300)
    professional_summary: str | None = Field(None, max_length=MAX_SUMMARY_CHARS)


class StudentProfileOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    user_id: int | None = None  # the student's login account (used by Edit Student)
    student_code: str
    email: str | None = None  # the student's login email (filled in by the students list)
    program_id: int | None
    batch_id: int | None
    first_name: str
    last_name: str
    gender: Gender | None
    year_of_passing: int | None = None
    passing_month: int | None = None
    city: str | None
    state: str | None
    country: str | None
    phone: str | None
    professional_email: str | None
    linkedin_url: str | None
    linkedin_verified_at: str | None = None
    portfolio_url: str | None
    github_url: str | None
    youtube_url: str | None
    artstation_url: str | None
    behance_url: str | None
    professional_summary: str | None
    profile_photo_asset_id: int | None = None
    approval_status: ApprovalStatus


class ProfessionalSummaryGenerationOut(BaseModel):
    summary: str = Field(max_length=MAX_SUMMARY_CHARS)


class EducationIn(BaseModel):
    qualification: str = Field(min_length=1, max_length=120)
    stream: str | None = Field(None, max_length=150)
    institution: str | None = Field(None, max_length=200)
    university_or_board: str | None = Field(None, max_length=200)
    completion_month: str | None = Field(None, max_length=7)
    grade: str | None = Field(None, max_length=30)

    @field_validator("completion_month")
    @classmethod
    def _completion_year_not_in_future(cls, value):
        if value and value[:4].isdigit() and int(value[:4]) > today_ist().year:
            raise ValueError(f"Year of passing cannot be later than the current year ({today_ist().year}).")
        return value


class EducationOut(EducationIn):
    model_config = ConfigDict(from_attributes=True)
    id: int


class EducationUpsertIn(EducationIn):
    id: int | None = None  # set for a card that's already saved, absent for a new one


class EducationSaveIn(BaseModel):
    """The whole education list, latest qualification first."""
    items: list[EducationUpsertIn] = Field(default_factory=list, max_length=20)


class SkillEntryIn(BaseModel):
    skill_id: int | None = None
    custom_name: str | None = Field(None, max_length=120)
    kind: SkillKind
    proficiency: ProficiencyLevel = ProficiencyLevel.BEGINNER
    is_primary: bool = False


class SkillEntryOut(SkillEntryIn):
    model_config = ConfigDict(from_attributes=True)
    id: int
    source: str
    name: str | None = None  # custom_name, or the linked master skill's name


class SoftwareSkillUpsertIn(BaseModel):
    id: int | None = None        # set for a row that's already saved
    skill_id: int | None = None  # set when it was picked from the programme's suggestions
    name: str = Field(min_length=1, max_length=120)
    proficiency: ProficiencyLevel = ProficiencyLevel.INTERMEDIATE


class SoftwareSkillsSaveIn(BaseModel):
    items: list[SoftwareSkillUpsertIn] = Field(default_factory=list, max_length=60)


class ProjectIn(BaseModel):
    program_project_id: int | None = None
    title_override: str | None = Field(None, max_length=200)
    description: str | None = Field(None, max_length=MAX_PROJECT_DESC_CHARS)
    tools: str | None = Field(None, max_length=255)
    project_url: str | None = Field(None, max_length=300)
    project_type: str | None = Field(None, max_length=40)
    role: str | None = Field(None, max_length=100)
    skill_ids: list[int] = []


class ProjectOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    program_project_id: int | None
    title_override: str | None
    description: str | None
    tools: str | None
    project_url: str | None
    project_type: str | None = None
    role: str | None = None
    title: str | None = None  # the student's title, or the curriculum project's


class ProjectUpsertIn(BaseModel):
    id: int | None = None                  # set for a card that's already saved
    program_project_id: int | None = None  # set when the title matches a curriculum project
    title: str = Field(min_length=1, max_length=200)
    project_type: str = Field(min_length=1, max_length=40)
    role: str = Field(min_length=1, max_length=100)
    tools: str = Field(min_length=1, max_length=255)
    description: str = Field(min_length=1, max_length=MAX_PROJECT_DESC_CHARS)
    project_url: str | None = Field(None, max_length=300)

    @field_validator("title", "project_type", "role", "tools", "description")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("This field is required")
        return value


class ProjectsSaveIn(BaseModel):
    """Every project card, latest first."""
    items: list[ProjectUpsertIn] = Field(default_factory=list, max_length=30)


class ExperienceIn(BaseModel):
    title: str = Field(min_length=1, max_length=150)
    organization: str = Field(min_length=1, max_length=150)
    employment_type: str | None = Field(None, max_length=40)
    start_month: str | None = Field(None, max_length=7)
    end_month: str | None = Field(None, max_length=7)
    description: str | None = Field(None, max_length=MAX_EXPERIENCE_DESC_CHARS)


class ExperienceOut(BaseModel):
    """Read-side shape: no length rules, since Position / Role may be blank."""
    model_config = ConfigDict(from_attributes=True)
    id: int
    title: str = ""
    organization: str
    employment_type: str | None = None
    start_month: str | None = None
    end_month: str | None = None
    is_current: bool = False
    description: str | None = None
    proof_asset_id: int | None = None
    proof_filename: str | None = None


class ExperienceUpsertIn(BaseModel):
    """Organisation, Position / Role, Type, Start, End (unless "Currently
    working here") and Responsibilities are all required. The supporting
    document is optional and uploaded separately, per entry."""
    id: int | None = None  # set for a card that's already saved
    organization: str = Field(min_length=1, max_length=150)
    title: str = Field(min_length=1, max_length=150)  # Position / Role
    employment_type: str = Field(min_length=1, max_length=40)
    start_month: str = Field(max_length=7)
    end_month: str | None = Field(None, max_length=7)
    is_current: bool = False
    description: str = Field(min_length=1, max_length=MAX_EXPERIENCE_DESC_CHARS)

    @field_validator("organization", "title", "employment_type", "description")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("This field is required")
        return value

    @field_validator("start_month", "end_month")
    @classmethod
    def _month_format(cls, value: str | None) -> str | None:
        if not value:
            return None
        if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", value):
            raise ValueError("must be a month like 2024-07")
        return value

    @model_validator(mode="after")
    def _dates_required(self) -> "ExperienceUpsertIn":
        if not self.start_month:
            raise ValueError("Start date is required")
        if not self.is_current and not self.end_month:
            raise ValueError("End date is required unless you are currently working here")
        return self


class ExperienceSaveIn(BaseModel):
    """Every experience card."""
    items: list[ExperienceUpsertIn] = Field(default_factory=list, max_length=30)


class CertificationIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    issuing_organization: str | None = Field(None, max_length=200)
    credential_id: str | None = Field(None, max_length=120)
    issue_date: date | None = None
    expiry_date: date | None = None
    credential_url: str | None = Field(None, max_length=300)


class CertificationOut(CertificationIn):
    model_config = ConfigDict(from_attributes=True)
    id: int
    proof_asset_id: int | None = None
    proof_filename: str | None = None


class CertificationUpsertIn(CertificationIn):
    id: int | None = None  # set for a card that's already saved


class CertificationSaveIn(BaseModel):
    """Every certification card. Proof files are attached separately, per certification."""
    items: list[CertificationUpsertIn] = Field(default_factory=list, max_length=40)


class AwardIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    issuer: str | None = Field(None, max_length=200)
    award_date: date | None = None
    description: str | None = Field(None, max_length=MAX_AWARD_DESC_CHARS)


class AwardUpsertIn(AwardIn):
    id: int | None = None  # set for a card that's already saved


class AwardSaveIn(BaseModel):
    """Every award card. Proof files are attached separately, per award."""
    items: list[AwardUpsertIn] = Field(default_factory=list, max_length=40)


class AwardOut(AwardIn):
    model_config = ConfigDict(from_attributes=True)
    id: int
    proof_asset_id: int | None = None
    proof_filename: str | None = None


class PlacementPreferenceIn(BaseModel):
    # Picked from the programme's career roles; the order they were clicked is the priority.
    role_priority_1: str | None = Field(None, max_length=150)
    role_priority_2: str | None = Field(None, max_length=150)
    role_priority_3: str | None = Field(None, max_length=150)
    preferred_locations: str | None = Field(None, max_length=255)
    work_mode: str | None = Field(None, max_length=40)
    employment_type: str | None = Field(None, max_length=40)
    expected_salary: str | None = Field(None, max_length=60)
    willing_to_relocate: bool = False
    notice_period: str | None = Field(None, max_length=60)
    open_to_internship: bool = True
    open_to_full_time: bool = True


class PlacementPreferenceOut(PlacementPreferenceIn):
    model_config = ConfigDict(from_attributes=True)
    id: int
    # Read-only: every role the student can pick from (the programme's Career Opportunities).
    target_job_roles: list[str] = []


class DeclarationAcceptIn(BaseModel):
    declaration_line_id: int
    accepted: bool


class DeclarationAcceptanceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    declaration_line_id: int
    accepted: bool


class SubmissionChecklistItem(BaseModel):
    code: str
    label: str
    satisfied: bool
    detail: str | None = None  # one line shown under the label
    blocking: bool = True      # False = informational: never stops a submission
    notice: bool = False       # True = worth a look even though it doesn't block (e.g. only 2 of 3 projects fit the CV)


class SubmissionChecklistOut(BaseModel):
    ready_to_submit: bool
    items: list[SubmissionChecklistItem]


class StudentRequestOut(BaseModel):
    id: int
    status: str
    submitted_at: str
    reviewed_at: str | None
    comments: str | None


class StudentRequestSummaryOut(BaseModel):
    total_requests: int
    pending_requests: int
    approved_requests: int
    rejected_requests: int
    # Faculty-approval attempts: at most `max_submissions`; after the last one is declined the profile is blocked.
    max_submissions: int = 2
    submissions_used: int = 0
    submissions_left: int = 2
    blocked: bool = False
    requests: list[StudentRequestOut]


class StudentFullDetailOut(BaseModel):
    """Everything a reviewer (faculty/admin) needs to actually evaluate a
    submission in one call, instead of stitching together the student's own
    per-section endpoints."""
    profile: StudentProfileOut
    education: list[EducationOut]
    skills: list[SkillEntryOut]
    projects: list[ProjectOut]
    experience: list[ExperienceOut]
    certifications: list[CertificationOut]
    awards: list[AwardOut]
    generated_resumes: list[GeneratedResumeOut] = []


class StudentDirectoryOut(BaseModel):
    """One row of the placement-facing "Approved Student Resumes &
    Portfolios" directory — pre-joined program/batch names, target job
    roles, and the student's latest generated PDF/website so the whole
    table renders from one call instead of N follow-up requests."""
    id: int
    student_code: str
    first_name: str
    last_name: str
    gender: Gender | None
    email: str | None
    phone: str | None
    program_name: str | None
    batch_name: str | None
    city: str | None
    state: str | None
    country: str | None
    linkedin_url: str | None
    linkedin_verified: bool
    portfolio_url: str | None
    github_url: str | None
    youtube_url: str | None
    artstation_url: str | None
    behance_url: str | None
    professional_summary: str | None
    target_job_roles: list[str]
    preferred_locations: str | None
    work_mode: str | None
    employment_type: str | None
    expected_salary: str | None
    willing_to_relocate: bool
    notice_period: str | None
    open_to_internship: bool
    open_to_full_time: bool
    approval_status: ApprovalStatus
    submitted_at: str | None
    resume_status: str  # "Completed" once the ATS PDF resume is generated, else "Pending"
    resume_pdf: GeneratedResumeOut | None
    resume_website: GeneratedResumeOut | None


class StudentDirectoryPageOut(BaseModel):
    items: list[StudentDirectoryOut]
    total: int
    page: int
    page_size: int
    approved_count: int
    pending_count: int


class SummaryTargetsIn(BaseModel):
    job_targets: list[str] = Field(default=[], max_length=3)  # the roles currently picked on the page (saved or not)


class SummarySamplesIn(BaseModel):
    job_targets: list[str] = Field(default=[], max_length=3)  # the roles currently picked on the page (saved or not)


class SummarySampleOut(BaseModel):
    style: str
    text: str


class SummarySamplesOut(BaseModel):
    samples: list[SummarySampleOut]
    targets: list[str]   # the job targets the samples were written for
    ai: bool             # False when the AI was unavailable and template wording was used
