from pydantic import BaseModel, ConfigDict, Field

from app.core.time import ISTDateTime
from app.models.placement import ApplicationStatus, ExtractionRunStatus, ExtractionTrigger


class JobSourceCreate(BaseModel):
    program_id: int
    label: str = Field(min_length=1, max_length=150)
    url: str = Field(min_length=5, max_length=500)
    cron_override: str | None = Field(None, description="5-field cron; blank = use the global default")


class JobSourceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    program_id: int
    label: str
    url: str
    is_active: bool
    cron_override: str | None
    last_run_at: str | None
    consecutive_failure_count: int


class JobOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    job_title: str
    company_name: str | None = None
    location: str | None
    work_mode: str | None
    employment_type: str | None
    experience_required: str | None = None
    salary_min: float | None = None
    salary_max: float | None = None
    posted_at: str | None = None
    application_url: str
    description: str | None
    required_skills: list[str] = []
    preferred_skills: list[str] = []
    created_at: ISTDateTime | None = None
    source: str = "ai_extraction"
    suggested_role: str | None = None
    typical_employers: str | None = None


class MatchedJobOut(BaseModel):
    job: JobOut
    matched_skills: list[str] = []
    missing_skills: list[str] = []
    role_priority: int | None = None   # 1-3 when the job serves one of the student's prioritised target roles
    match_score: float
    required_skill_score: float
    preferred_skill_score: float
    program_career_score: float
    application_status: str | None = None


class SuggestionResult(BaseModel):
    generated: int = 0
    roles: list[str] = []
    skipped_fresh: list[str] = []
    error: str | None = None


class ApplicationStatusUpdate(BaseModel):
    status: ApplicationStatus
    remarks: str | None = None


class SharedDetailsOut(BaseModel):
    """What Training & Placement did for this student on this job - shown in the student's Application History."""
    submission_id: int
    channel: str                       # email | portal | manual
    shared_at: str
    shared_by: str
    job_target: str
    employer_name: str | None = None
    employer_website: str | None = None
    employer_domain: str | None = None
    employer_email: str | None = None
    employer_phone: str | None = None
    employer_contact_name: str | None = None
    employer_response: str | None = None
    responded_at: str | None = None
    email_status: str = "not_applicable"   # sent | failed (employer e-mail still to be delivered) | not_applicable


class JobApplicationOut(BaseModel):
    id: int
    job: JobOut
    status: ApplicationStatus
    applied_at: str | None
    remarks: str | None
    updated_at: ISTDateTime | None = None
    shared: SharedDetailsOut | None = None


class JobDashboardSummary(BaseModel):
    recommended_count: int
    viewed_count: int
    applied_count: int
    in_progress_count: int  # shortlisted + interview
    selected_count: int
    rejected_count: int
    total_applications: int


class ExtractionRunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    job_source_id: int
    trigger: ExtractionTrigger
    status: ExtractionRunStatus
    started_at: str
    finished_at: str | None
    jobs_extracted: int
    jobs_new: int
    jobs_updated: int
    jobs_failed: int
    error_message: str | None
    retry_count: int


class SchedulerConfigOut(BaseModel):
    default_cron: str
    timezone: str


class SchedulerConfigUpdate(BaseModel):
    default_cron: str = Field(description="5-field cron, e.g. '0 7 * * *' for every morning at 07:00")


# ---------------------------------------------------------------- TPO: AI Job Finder + submissions
class FinderTargetOut(BaseModel):
    name: str
    open_jobs: int = 0


class FinderProgramOut(BaseModel):
    id: int
    name: str
    targets: list[FinderTargetOut]
    last_run_at: str | None = None
    last_run_status: str | None = None
    last_run_new: int = 0
    providers: list[str] = []


class EmployerOut(BaseModel):
    company_id: int
    name: str
    website: str | None = None
    domain: str | None = None
    emails: list[dict] = []              # [{email, source: saved|website, kind: hr|general|other, page}]
    best_email: str | None = None
    contact_name: str | None = None
    contact_title: str | None = None
    phone: str | None = None
    phone_source: str | None = None
    enrichment_status: str | None = None
    enrichment_note: str | None = None
    enriched_at: str | None = None


class FinderOpeningOut(BaseModel):
    id: int
    job_title: str
    company_name: str | None = None
    job_target: str | None = None
    location: str | None = None
    work_mode: str | None = None
    employment_type: str | None = None
    experience_required: str | None = None
    salary_min: float | None = None
    salary_max: float | None = None
    posted_at: str | None = None
    description: str | None = None
    application_url: str
    source: str
    is_live: bool                    # a real posting from a job-search API, not an AI-suggested profile
    attribution: str | None = None
    typical_employers: str | None = None
    company_id: int | None = None
    company_website: str | None = None
    company_domain: str | None = None      # employer web domain (from its website, or the e-mail address)
    contact_email: str | None = None       # saved on the company, else an address found in the posting text
    contact_email_source: str | None = None  # "saved" | "posting"
    contact_emails: list[str] = []           # every address known: the saved one first, then any found in the posting
    contact_name: str | None = None
    contact_phone: str | None = None
    contact_phone_source: str | None = None
    contact_email_info: list[dict] = []      # [{email, source: saved|website|posting, kind: hr|general|other, page}]
    contact_title: str | None = None
    enrichment_status: str | None = None     # found | none | failed | None (never looked up)
    enrichment_note: str | None = None
    enriched_at: str | None = None
    enrichment_pages: list[str] = []
    employers: list[EmployerOut] = []        # every employer captured for this opening (its own, or the typical ones)
    required_skills: list[str] = []
    preferred_skills: list[str] = []
    portal: str | None = None        # LinkedIn / Naukri / Indeed / ... when the link is on a known portal
    shared_count: int = 0            # students already submitted against this opening
    last_seen_at: str | None = None


class EligibleStudentOut(BaseModel):
    id: int
    name: str
    student_code: str
    batch_name: str | None = None
    email: str | None = None
    match_score: float
    matched_skills: list[str] = []
    missing_skills: list[str] = []
    role_priority: int | None = None
    target_match: bool = False       # the student has this job target among their prioritised roles
    has_resume: bool
    resume_id: int | None = None
    resume_created_at: ISTDateTime | None = None
    already_shared: bool = False


class SubmissionCreate(BaseModel):
    job_id: int
    job_target: str = Field(min_length=1, max_length=150)
    student_ids: list[int] = Field(min_length=1, max_length=100)
    channel: str = Field(pattern="^(email|portal|manual)$")
    employer_email: str | None = Field(None, max_length=200)
    subject: str | None = Field(None, max_length=250)
    message: str | None = Field(None, max_length=4000)
    company_id: int | None = None  # which of the opening's employers this goes to


class SubmissionStudentOut(BaseModel):
    id: int
    student_id: int
    name: str
    student_code: str
    match_score: float | None = None
    status: ApplicationStatus
    employer_response: str | None = None
    responded_at: str | None = None
    has_resume: bool = False


class SubmissionOut(BaseModel):
    id: int
    job_id: int
    job_title: str
    company_name: str | None = None
    application_url: str
    program_id: int
    program_name: str
    job_target: str
    channel: str
    employer_email: str | None = None
    submitted_by: str
    submitted_at: str
    email_status: str
    email_error: str | None = None
    employer_name: str | None = None
    employer_domain: str | None = None
    employer_phone: str | None = None
    employer_contact_name: str | None = None
    employer_website: str | None = None
    employer_contact_email: str | None = None
    students: list[SubmissionStudentOut]


class SubmissionStudentUpdate(BaseModel):
    status: ApplicationStatus | None = None
    employer_response: str | None = Field(None, max_length=2000)


class EmployerUpdate(BaseModel):
    """What the TPO knows about an employer: saved on the company and reused for all its openings."""
    company_name: str | None = Field(None, max_length=200)  # needed only when the opening has no company yet
    website: str | None = Field(None, max_length=300)
    contact_name: str | None = Field(None, max_length=150)
    contact_email: str | None = Field(None, max_length=200)
    contact_phone: str | None = Field(None, max_length=40)


class EmailDraftIn(BaseModel):
    job_id: int
    job_target: str = Field(min_length=1, max_length=150)
    student_ids: list[int] = Field(default=[], max_length=100)
    company_id: int | None = None


class EmailDraftOut(BaseModel):
    subject: str
    message: str
    ai: bool  # False when the AI was unavailable and the standard wording was used


class ResendIn(BaseModel):
    employer_email: str | None = Field(None, max_length=200)  # correct the address when retrying
