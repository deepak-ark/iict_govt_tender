"""TPO workflow: AI Job Finder -> pick a programme and job target -> choose matching students -> share their resumes
with the employer (e-mail from the portal) or record an application made on the job portal -> track the outcome."""
import json
import re
from datetime import datetime, timezone
from urllib.parse import urlparse

from fastapi import APIRouter, Depends
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import get_db, require_permission
from app.core.config import settings
from app.core.exceptions import ConflictError, NotFoundError, ValidationAppError
from app.core.logging import logger
from app.models.auth import User
from app.models.placement import (
    ApplicationStatus, Company, Job, JobFinderRun, PlacementSubmission, PlacementSubmissionStudent, StudentJobApplication,
    SubmissionChannel,
)
from app.models.program import Program
from app.models.student import ApprovalStatus, GeneratedResume, GeneratedResumeKind, StudentProfile
from app.models.workflow import NotificationType
from app.schemas.job import (
    EligibleStudentOut, FinderOpeningOut, FinderProgramOut, FinderTargetOut, SubmissionCreate, SubmissionOut,
    SubmissionStudentOut, SubmissionStudentUpdate, EmployerUpdate, EmployerOut, EmailDraftIn, EmailDraftOut, ResendIn,
)
from app.services.career_roles import available_roles_for, roles_for_program, selected_roles_for
from app.services.email_draft import draft_share_email
from app.services.email_templates import LOGO_CID, logo_bytes
from app.services.share_email import candidate_share_email
from app.services.file_storage import get_storage
from app.services.job_providers import configured_providers
from app.services.matching import compute_match
from app.services import notifications
from app.services.notifications import notify_user, send_email

router = APIRouter(prefix="/job-finder", tags=["job-finder"])

LIVE_SOURCES = {"adzuna", "jooble", "ai_extraction"}
PORTALS = {
    "linkedin.com": "LinkedIn", "naukri.com": "Naukri", "indeed.com": "Indeed", "foundit.in": "Foundit",
    "glassdoor.com": "Glassdoor", "adzuna.in": "Adzuna", "adzuna.com": "Adzuna", "jooble.org": "Jooble",
    "instahyre.com": "Instahyre", "wellfound.com": "Wellfound",
}
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
FIND_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
PHONE_RE = re.compile(r"(?<![\w@])(?:\+91[\s-]?|0)?[6-9]\d{4}[\s-]?\d{5}(?!\d)|(?<![\w@])\+\d{1,3}[\s-]?\d{2,5}[\s-]?\d{3,5}[\s-]?\d{3,5}(?!\d)")
FREE_MAIL = {"gmail.com", "yahoo.com", "yahoo.in", "outlook.com", "hotmail.com", "rediffmail.com", "icloud.com"}
MAX_EMAIL_STUDENTS = 15
MAX_EMAIL_BYTES = 7 * 1024 * 1024
RESPONSE_STATUSES = {
    ApplicationStatus.APPLIED, ApplicationStatus.SHORTLISTED, ApplicationStatus.INTERVIEW, ApplicationStatus.SELECTED,
    ApplicationStatus.REJECTED, ApplicationStatus.WITHDRAWN,
}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _portal(url: str | None) -> str | None:
    host = (urlparse(url or "").hostname or "").lower()
    for domain, name in PORTALS.items():
        if host == domain or host.endswith("." + domain):
            return name
    return None


def _host(url: str | None) -> str | None:
    host = (urlparse(url or "").hostname or "").lower()
    return host[4:] if host.startswith("www.") else host or None


def _contact_for(company: Company | None, text: str) -> dict:
    """Employer details for an opening, best source first: typed in by the TPO, found on the employer's website, stated in the posting."""
    auto: dict = {}
    if company is not None and company.enrichment:
        try:
            auto = json.loads(company.enrichment)
        except ValueError:
            auto = {}
    website = (company.website if company else None) or auto.get("website")
    info: list[dict] = []
    seen: set[str] = set()

    def add(email: str, source: str, kind: str | None = None, page: str | None = None) -> None:
        if email and email.lower() not in seen:
            seen.add(email.lower())
            info.append({"email": email, "source": source, "kind": kind, "page": page})

    if company and company.contact_email:
        add(company.contact_email, "saved")
    for item in auto.get("emails") or []:
        add(item.get("email", ""), "website", item.get("kind"), item.get("page"))
    for e in dict.fromkeys(FIND_EMAIL_RE.findall(text)):
        if not e.lower().endswith((".png", ".jpg", ".gif")):
            add(e, "posting")

    phone, phone_source = (company.contact_phone, "saved") if company and company.contact_phone else (None, None)
    if not phone and auto.get("phones"):
        phone, phone_source = auto["phones"][0], "website"
    if not phone:
        match = PHONE_RE.search(text)
        if match:
            phone, phone_source = match.group(0).strip(), "posting"

    first = info[0] if info else None
    domain = _host(website) or next((i["email"].split("@")[1].lower() for i in info if i["email"].split("@")[1].lower() not in FREE_MAIL), None)
    return {
        "company_id": company.id if company else None, "company_website": website, "company_domain": domain,
        "contact_email": first["email"] if first else None, "contact_email_source": first["source"] if first else None,
        "contact_emails": [i["email"] for i in info], "contact_email_info": info,
        "contact_name": (company.contact_name if company else None) or auto.get("contact_name"),
        "contact_title": auto.get("contact_title"), "contact_phone": phone, "contact_phone_source": phone_source,
        "enrichment_status": company.enrichment_status if company else None, "enrichment_note": auto.get("note"),
        "enriched_at": company.enriched_at if company else None, "enrichment_pages": auto.get("pages") or [],
    }


def _company_contact(job: Job) -> dict:
    return _contact_for(job.company, job.description or "")


def _employer_out(company: Company) -> EmployerOut:
    c = _contact_for(company, "")
    return EmployerOut(
        company_id=company.id, name=company.name, website=c["company_website"], domain=c["company_domain"],
        emails=c["contact_email_info"], best_email=c["contact_email"], contact_name=c["contact_name"],
        contact_title=c["contact_title"], phone=c["contact_phone"], phone_source=c["contact_phone_source"],
        enrichment_status=company.enrichment_status, enrichment_note=c["enrichment_note"], enriched_at=company.enriched_at,
    )


def _contactable_employers(job: Job) -> list[Company]:
    """Employers of an opening that have at least one contact e-mail (saved, found on their website, or in the posting)."""
    out = []
    for company in _employers_of(job):
        if _contact_for(company, job.description or "" if job.company is not None else "")["contact_emails"]:
            out.append(company)
    return out


def _is_contactable(job: Job) -> bool:
    """An opening is listed only when someone's resumes can be sent somewhere: it has a contact e-mail."""
    if job.company is not None:
        return bool(_contact_for(job.company, job.description or "")["contact_emails"])
    return bool(_contactable_employers(job))


def _employers_of(job: Job) -> list[Company]:
    """The employers behind an opening: its own company, else the ones captured from the AI profile."""
    if job.company is not None:
        return [job.company]
    return [link.company for link in job.employer_links]


def _program(db: Session, program_id: int) -> Program:
    program = db.get(Program, program_id)
    if program is None:
        raise NotFoundError("Program", program_id)
    return program


def _in_target(job: Job, role: str) -> bool:
    """A job belongs to a job target when the Job Finder tagged it, or (older scraped postings) its title names the role."""
    if job.job_target:
        return job.job_target.strip().lower() == role.strip().lower()
    title = job.job_title.lower()
    return role.lower() in title or title in role.lower()


def _latest_pdf(db: Session, student_id: int) -> GeneratedResume | None:
    return db.query(GeneratedResume).filter(
        GeneratedResume.student_id == student_id, GeneratedResume.kind == GeneratedResumeKind.PDF,
    ).order_by(GeneratedResume.id.desc()).first()


# ------------------------------------------------------------------ programmes, openings, fetching
@router.get("/programs", response_model=list[FinderProgramOut], dependencies=[Depends(require_permission("placement.view"))])
def finder_programs(db: Session = Depends(get_db)):
    out = []
    for program in db.query(Program).order_by(Program.name).all():
        roles = roles_for_program(program)
        if not roles:
            continue
        jobs = [j for j in db.query(Job).filter(Job.program_id == program.id, Job.is_active.is_(True)).all() if _is_contactable(j)]
        last = db.query(JobFinderRun).filter(JobFinderRun.program_id == program.id).order_by(JobFinderRun.id.desc()).first()
        out.append(FinderProgramOut(
            id=program.id, name=program.name,
            targets=[FinderTargetOut(name=r, open_jobs=sum(1 for j in jobs if _in_target(j, r))) for r in roles],
            last_run_at=last.finished_at or last.started_at if last else None,
            last_run_status=last.status if last else None, last_run_new=last.jobs_new if last else 0,
            providers=(last.providers or "").split(",") if last and last.providers else [],
        ))
    return out


@router.get("/config", response_model=dict, dependencies=[Depends(require_permission("placement.view"))])
def finder_config(db: Session = Depends(get_db)):
    from app.models.system import SystemConfig
    from app.workers.scheduler import JOB_FINDER_CRON_CONFIG_KEY

    row = db.query(SystemConfig).filter(SystemConfig.key == JOB_FINDER_CRON_CONFIG_KEY).one_or_none()
    return {
        "cron": row.value if row else settings.JOB_FINDER_CRON, "timezone": settings.SCHEDULER_TIMEZONE,
        "live_providers": configured_providers(), "email_provider": settings.EMAIL_PROVIDER,
    }


def _opening_out(j: Job, db: Session, roles: list[str] | None = None) -> FinderOpeningOut:
    if roles is None:
        roles = roles_for_program(db.get(Program, j.program_id)) if j.program_id else []
    shared = db.query(func.count(PlacementSubmissionStudent.id)).join(PlacementSubmission).filter(PlacementSubmission.job_id == j.id).scalar() or 0
    live = j.source in LIVE_SOURCES
    return FinderOpeningOut(
        id=j.id, job_title=j.job_title, company_name=j.company_name,
        job_target=j.job_target or next((r for r in roles if _in_target(j, r)), None), location=j.location,
        work_mode=j.work_mode, employment_type=j.employment_type.value if j.employment_type else None,
        experience_required=j.experience_required, salary_min=j.salary_min, salary_max=j.salary_max,
        posted_at=j.posted_at, description=j.description, application_url=j.application_url, source=j.source,
        is_live=live, attribution=j.typical_employers if live else None,
        typical_employers=None if live else j.typical_employers, required_skills=j.required_skills,
        preferred_skills=j.preferred_skills, **_company_contact(j), portal=_portal(j.application_url), shared_count=int(shared),
        last_seen_at=j.last_seen_at, employers=[_employer_out(c) for c in _contactable_employers(j)],
    )


@router.get("/openings", response_model=list[FinderOpeningOut], dependencies=[Depends(require_permission("placement.view"))])
def finder_openings(program_id: int, job_target: str | None = None, q: str | None = None, db: Session = Depends(get_db)):
    _program(db, program_id)
    jobs = db.query(Job).filter(Job.program_id == program_id, Job.is_active.is_(True)).order_by(Job.last_seen_at.desc(), Job.id.desc()).all()
    jobs = [j for j in jobs if _is_contactable(j)]  # openings without a contact e-mail are not shown
    if job_target:
        jobs = [j for j in jobs if _in_target(j, job_target)]
    if q:
        needle = q.strip().lower()
        jobs = [j for j in jobs if needle in j.job_title.lower() or needle in (j.company_name or "").lower()]
    roles = roles_for_program(db.get(Program, program_id))
    return [_opening_out(j, db, roles) for j in jobs]


@router.get("/tenders", response_model=list[dict], dependencies=[Depends(require_permission("placement.view"))])
def education_tenders(q: str):
    """The AI searches the internet for education-domain tenders / bids / RFPs matching the keyword typed in
    'Search openings' (the older keyword-only web search is kept in app.services.tender_search)."""
    from app.core.exceptions import AIProviderError
    from app.services.tender_ai_search import search_education_tenders_ai

    if not q.strip():
        raise ValidationAppError("Type a keyword to search tenders, e.g. 'smart classroom' or 'ICT lab'.")
    try:
        return search_education_tenders_ai(q)
    except AIProviderError as exc:
        logger.warning("tender_ai_search_failed q={} error={}", q, exc)
        raise ValidationAppError(f"AI tender search is not available right now: {exc}")


@router.put("/openings/{job_id}/employer",response_model=FinderOpeningOut, dependencies=[Depends(require_permission("placement.manage"))])
def save_employer(job_id: int, payload: EmployerUpdate, db: Session = Depends(get_db)):
    """The TPO adds or corrects the employer's contact details; they are kept on the company for all its openings."""
    job = db.get(Job, job_id)
    if job is None:
        raise NotFoundError("Job", job_id)
    email = (payload.contact_email or "").strip()
    if email and not EMAIL_RE.match(email):
        raise ValidationAppError("Enter a valid e-mail address for the employer.")
    website = (payload.website or "").strip()
    if website and not website.lower().startswith(("http://", "https://")):
        website = "https://" + website
    if website and not _host(website):
        raise ValidationAppError("Enter a valid website address.")
    company = job.company
    if company is None:
        name = (payload.company_name or "").strip()
        if not name:
            raise ValidationAppError("Enter the employer's name to save their details.")
        company = db.query(Company).filter(Company.name == name[:200]).one_or_none() or Company(name=name[:200])
        db.add(company)
        db.flush()
        job.company_id = company.id
    company.website = website or None
    company.contact_email = email or None
    company.contact_name = (payload.contact_name or "").strip() or None
    company.contact_phone = (payload.contact_phone or "").strip() or None
    db.commit()
    db.refresh(job)
    return _opening_out(job, db)


@router.post("/employers/{company_id}/enrich", response_model=EmployerOut, dependencies=[Depends(require_permission("placement.manage"))])
def enrich_one_employer(company_id: int, db: Session = Depends(get_db)):
    """Automatic lookup for one captured employer (website -> contact pages -> AI picks the HR details)."""
    from app.services.employer_enrichment import enrich_company

    company = db.get(Company, company_id)
    if company is None:
        raise NotFoundError("Employer", company_id)
    enrich_company(db, company)
    db.refresh(company)
    return _employer_out(company)


@router.put("/employers/{company_id}", response_model=EmployerOut, dependencies=[Depends(require_permission("placement.manage"))])
def save_one_employer(company_id: int, payload: EmployerUpdate, db: Session = Depends(get_db)):
    company = db.get(Company, company_id)
    if company is None:
        raise NotFoundError("Employer", company_id)
    email = (payload.contact_email or "").strip()
    if email and not EMAIL_RE.match(email):
        raise ValidationAppError("Enter a valid e-mail address for the employer.")
    website = (payload.website or "").strip()
    if website and not website.lower().startswith(("http://", "https://")):
        website = "https://" + website
    company.website = website or company.website
    company.contact_email = email or None
    company.contact_name = (payload.contact_name or "").strip() or None
    company.contact_phone = (payload.contact_phone or "").strip() or None
    db.commit()
    return _employer_out(company)


@router.post("/openings/{job_id}/employer/enrich", response_model=FinderOpeningOut, dependencies=[Depends(require_permission("placement.manage"))])
def enrich_employer(job_id: int, db: Session = Depends(get_db)):
    """Looks the employer up automatically: official website -> contact / careers pages -> AI picks the HR details."""
    from app.services.employer_enrichment import enrich_company

    job = db.get(Job, job_id)
    if job is None:
        raise NotFoundError("Job", job_id)
    if job.company is None:
        raise ValidationAppError(
            "This opening is an AI-suggested profile, so it is not tied to one employer. Add the employer's name under "
            "'Add contact details' first, or open a live listing."
        )
    enrich_company(db, job.company, job)
    db.refresh(job)
    return _opening_out(job, db)


@router.post("/fetch", response_model=dict, dependencies=[Depends(require_permission("placement.manage"))])
def fetch_now(payload: dict, db: Session = Depends(get_db)):
    """'Fetch now' for one programme (the same job the midnight schedule runs for all of them)."""
    program = _program(db, int(payload.get("program_id") or 0))
    from app.workers.tasks.job_finder_tasks import fetch_program_task

    try:
        task = fetch_program_task.delay(program.id, trigger="manual", force=bool(payload.get("force")))
        return {"queued": True, "task_id": task.id}
    except Exception as exc:  # noqa: BLE001 - broker down: run it here so the TPO still gets results
        logger.warning("job_finder_queue_unavailable, running inline: {}", exc)
        result = fetch_program_task.run(program.id, trigger="manual", force=bool(payload.get("force")))
        return {"queued": False, **result}


@router.get("/runs", response_model=list[dict], dependencies=[Depends(require_permission("placement.view"))])
def finder_runs(program_id: int | None = None, limit: int = 20, db: Session = Depends(get_db)):
    query = db.query(JobFinderRun)
    if program_id:
        query = query.filter(JobFinderRun.program_id == program_id)
    return [
        {
            "id": r.id, "program_id": r.program_id, "trigger": r.trigger, "status": r.status, "started_at": r.started_at,
            "finished_at": r.finished_at, "providers": r.providers, "targets_searched": r.targets_searched,
            "jobs_new": r.jobs_new, "jobs_updated": r.jobs_updated, "error_message": r.error_message,
        }
        for r in query.order_by(JobFinderRun.id.desc()).limit(min(limit, 100)).all()
    ]


# ------------------------------------------------------------------ choosing students
@router.get("/openings/{job_id}/students", response_model=list[EligibleStudentOut], dependencies=[Depends(require_permission("placement.view"))])
def eligible_students(job_id: int, job_target: str, db: Session = Depends(get_db)):
    """Approved students of the job's programme, best match first. A student without a generated PDF resume can be
    listed but not e-mailed."""
    job = db.get(Job, job_id)
    if job is None or job.program_id is None:
        raise NotFoundError("Job", job_id)
    students = db.query(StudentProfile).filter(
        StudentProfile.program_id == job.program_id, StudentProfile.approval_status == ApprovalStatus.APPROVED,
    ).all()
    shared_ids = {
        row[0] for row in db.query(PlacementSubmissionStudent.student_id)
        .join(PlacementSubmission).filter(PlacementSubmission.job_id == job_id).all()
    }
    target = job_target.strip().lower()
    users = {u.id: u for u in db.query(User).filter(User.id.in_([s.user_id for s in students] or [0])).all()}
    out = []
    for s in students:
        m = compute_match(db, student=s, job=job)
        picks = [r.lower() for r in (selected_roles_for(s) or available_roles_for(s))]
        resume = _latest_pdf(db, s.id)
        out.append(EligibleStudentOut(
            id=s.id, name=f"{s.first_name} {s.last_name}".strip(), student_code=s.student_code,
            batch_name=s.batch.name if s.batch else None, email=s.professional_email or (users[s.user_id].email if s.user_id in users else None),
            match_score=m.final_score, matched_skills=m.matched_skills or [], missing_skills=m.missing_skills or [],
            role_priority=(picks.index(target) + 1) if target in picks and selected_roles_for(s) else None,
            target_match=target in picks, has_resume=resume is not None, resume_id=resume.id if resume else None,
            resume_created_at=resume.created_at if resume else None, already_shared=s.id in shared_ids,
        ))
    out.sort(key=lambda e: (e.target_match, e.match_score), reverse=True)
    return out


# ------------------------------------------------------------------ sharing resumes
def _safe(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", name).strip("_") or "Resume"


def _email_body(job: Job, target: str, students: list[StudentProfile], sender: User, message: str | None, programme: str = ""):
    """(plain text, branded HTML). The students' names are not listed in the body - their resumes are attached."""
    text_message = (message or "").strip() or (
        f"Dear Hiring Team,\n\nPlease find attached the resumes of {len(students)} candidate{'s' if len(students) != 1 else ''} from the "
        f"Indian Institute of Creative Technologies (IICT) for the {job.job_title} opening"
        f"{' at ' + job.company_name if job.company_name else ''}. We would be glad to arrange interviews at your convenience."
    )
    html, text = candidate_share_email(
        message=text_message, job_title=job.job_title, employer_name=job.company_name, job_target=target,
        programme=programme or (job.program.name if job.program else ""), resume_count=len(students), sender_name=sender.full_name,
    )
    return text, html


def _logo() -> dict[str, bytes] | None:
    data = logo_bytes()
    return {LOGO_CID: data} if data else None


@router.post("/email-draft", response_model=EmailDraftOut, dependencies=[Depends(require_permission("placement.manage"))])
def email_draft(payload: EmailDraftIn, db: Session = Depends(get_db)):
    """The AI writes the covering e-mail (subject + message) for sharing resumes against a job target."""
    job = db.get(Job, payload.job_id)
    if job is None or job.program_id is None:
        raise NotFoundError("Job", payload.job_id)
    program = _program(db, job.program_id)
    target = {r.lower(): r for r in roles_for_program(program)}.get(payload.job_target.strip().lower())
    if target is None:
        raise ValidationAppError(f"'{payload.job_target}' is not a job target of {program.name}.")
    employers = _employers_of(job)
    employer = next((c for c in employers if c.id == payload.company_id), None) if payload.company_id else (employers[0] if len(employers) == 1 else None)
    students = db.query(StudentProfile).filter(StudentProfile.id.in_(payload.student_ids or [0]), StudentProfile.program_id == program.id).all()
    contact = _contact_for(employer, "")["contact_name"] if employer is not None else None
    draft = draft_share_email(db, job=job, target=target, program=program, students=students, employer=employer, contact_name=contact)
    return EmailDraftOut(subject=draft.subject, message=draft.body, ai=draft.ai)


@router.post("/submissions", response_model=SubmissionOut, status_code=201)
def create_submission(
    payload: SubmissionCreate, db: Session = Depends(get_db), user: User = Depends(require_permission("placement.manage")),
):
    job = db.get(Job, payload.job_id)
    if job is None or job.program_id is None:
        raise NotFoundError("Job", payload.job_id)
    program = _program(db, job.program_id)
    roles = {r.lower(): r for r in roles_for_program(program)}
    target = roles.get(payload.job_target.strip().lower())
    if target is None:
        raise ValidationAppError(f"'{payload.job_target}' is not a job target of {program.name}.")

    ids = list(dict.fromkeys(payload.student_ids))
    students = db.query(StudentProfile).filter(StudentProfile.id.in_(ids)).all()
    by_id = {s.id: s for s in students}
    for sid in ids:
        s = by_id.get(sid)
        if s is None or s.program_id != program.id:
            raise ValidationAppError("Every selected student must belong to the job's programme.")
        if s.approval_status != ApprovalStatus.APPROVED:
            raise ValidationAppError(f"{s.first_name} {s.last_name}'s profile is not approved yet.")
    already = {
        row[0] for row in db.query(PlacementSubmissionStudent.student_id)
        .join(PlacementSubmission).filter(PlacementSubmission.job_id == job.id, PlacementSubmissionStudent.student_id.in_(ids)).all()
    }
    if already:
        names = ", ".join(f"{by_id[i].first_name} {by_id[i].last_name}" for i in already)
        raise ConflictError(
            f"Already shared for this opening: {names}. A resume can be shared once per opening - deselect them "
            "(they can still be shared for other openings)."
        )

    employers = _employers_of(job)
    employer = next((c for c in employers if c.id == payload.company_id), None) if payload.company_id else (employers[0] if len(employers) == 1 else None)
    if payload.company_id and employer is None:
        raise ValidationAppError("That employer is not one of this opening's employers.")
    resumes = {sid: _latest_pdf(db, sid) for sid in ids}
    channel = SubmissionChannel(payload.channel)
    email_status, email_error = "not_applicable", None
    if channel == SubmissionChannel.EMAIL:
        to = (payload.employer_email or "").strip()
        if not EMAIL_RE.match(to):
            raise ValidationAppError("Enter the employer's e-mail address to share the resumes.")
        if len(ids) > MAX_EMAIL_STUDENTS:
            raise ValidationAppError(f"At most {MAX_EMAIL_STUDENTS} resumes can be e-mailed at once.")
        missing = [f"{by_id[i].first_name} {by_id[i].last_name}" for i in ids if resumes[i] is None]
        if missing:
            raise ValidationAppError(f"No generated resume yet for: {', '.join(missing)}. They need to generate their ATS resume first.")
        storage = get_storage()
        attachments, total = [], 0
        for sid in ids:
            data = storage.read_bytes(resumes[sid].file_asset.storage_path)
            total += len(data)
            s = by_id[sid]
            attachments.append((f"{_safe(s.first_name + '_' + s.last_name)}_Resume.pdf", data, "application/pdf"))
        if total > MAX_EMAIL_BYTES:
            raise ValidationAppError("The resumes are too large to send in one e-mail. Select fewer students.")
        subject, message = (payload.subject or "").strip(), (payload.message or "").strip()
        if not message:  # nothing written: the AI writes it for this job target rather than sending a stock paragraph
            contact = _contact_for(employer, "")["contact_name"] if employer is not None else None
            draft = draft_share_email(db, job=job, target=target, program=program, students=[by_id[i] for i in ids], employer=employer, contact_name=contact)
            message, subject = draft.body, subject or draft.subject
        subject = subject or f"IICT candidates for {job.job_title}"
        payload.subject, payload.message = subject, message
        text, html = _email_body(job, target, [by_id[i] for i in ids], user, message, program.name)
        if send_email(to=to, subject=subject, body=text, html_body=html, attachments=attachments, inline_images=_logo(), reply_to=user.email):
            email_status = "sent"
        else:
            # The e-mail service is down or refused it. The sharing is still recorded against the students (so it shows in
            # Submissions and in their history) and can be re-sent once e-mail works.
            email_status, email_error = "failed", notifications.last_error or "The e-mail service did not accept the message."

    if channel == SubmissionChannel.EMAIL and employer is not None and (payload.employer_email or "").strip():
        employer.contact_email = payload.employer_email.strip()  # remembered for this employer's next opening
    snap = _contact_for(employer, "") if employer is not None else {}

    now = _now()
    submission = PlacementSubmission(
        job_id=job.id, program_id=program.id, job_target=target, channel=channel,
        employer_email=(payload.employer_email or None) if channel == SubmissionChannel.EMAIL else None,
        subject=payload.subject, message=payload.message, submitted_by_user_id=user.id, submitted_at=now, email_status=email_status, email_error=email_error,
        employer_company_id=employer.id if employer else None, employer_name=employer.name if employer else job.company_name,
        employer_domain=snap.get("company_domain"), employer_phone=snap.get("contact_phone"), employer_contact_name=snap.get("contact_name"),
        employer_website=snap.get("company_website"),
        employer_contact_email=((payload.employer_email or "").strip() or None) if channel == SubmissionChannel.EMAIL else snap.get("contact_email"),
    )
    db.add(submission)
    db.flush()
    for sid in ids:
        s = by_id[sid]
        m = compute_match(db, student=s, job=job)
        db.add(PlacementSubmissionStudent(
            submission_id=submission.id, job_id=job.id, student_id=sid, generated_resume_id=resumes[sid].id if resumes[sid] else None,
            match_score=m.final_score, status=ApplicationStatus.APPLIED,
        ))
        _sync_student_application(db, s.id, job.id, ApplicationStatus.APPLIED, "Shared by Training & Placement", now)
        if s.user_id and email_status != "failed":  # a failed e-mail is announced to the student once it is actually sent
            notify_user(
                db, user_id=s.user_id, type_=NotificationType.SYSTEM, title="Your profile was shared with an employer",
                body=f"Training & Placement shared your resume for {job.job_title}" + (f" at {job.company_name}." if job.company_name else "."),
                related_entity_type="job", related_entity_id=job.id,
            )
    try:
        db.commit()
    except IntegrityError:  # two TPOs sharing the same student for the same opening at the same moment
        db.rollback()
        raise ConflictError("One of these students was just shared for this opening by someone else. Reload and try again.")
    db.refresh(submission)
    return _submission_out(submission, db)


def _sync_student_application(db: Session, student_id: int, job_id: int, status: ApplicationStatus, remarks: str | None, now: str | None = None) -> None:
    """Keeps the student's own Application History in step with what the TPO records."""
    app = db.query(StudentJobApplication).filter(
        StudentJobApplication.student_id == student_id, StudentJobApplication.job_id == job_id
    ).one_or_none()
    if app is None:
        app = StudentJobApplication(student_id=student_id, job_id=job_id)
        db.add(app)
    app.status = status
    if remarks:
        app.remarks = remarks[:500]
    if status == ApplicationStatus.APPLIED and not app.applied_at:
        app.applied_at = now or _now()


# ------------------------------------------------------------------ tracking
def _submission_out(sub: PlacementSubmission, db: Session) -> SubmissionOut:
    return SubmissionOut(
        id=sub.id, job_id=sub.job_id, job_title=sub.job.job_title, company_name=sub.job.company_name,
        application_url=sub.job.application_url, program_id=sub.program_id, program_name=sub.program.name,
        job_target=sub.job_target, channel=sub.channel.value, employer_email=sub.employer_email,
        submitted_by=sub.submitted_by.full_name, submitted_at=sub.submitted_at, email_status=sub.email_status, email_error=sub.email_error,
        employer_name=sub.employer_name, employer_domain=sub.employer_domain, employer_phone=sub.employer_phone,
        employer_contact_name=sub.employer_contact_name, employer_website=sub.employer_website,
        employer_contact_email=sub.employer_contact_email,
        students=[
            SubmissionStudentOut(
                id=r.id, student_id=r.student_id, name=f"{r.student.first_name} {r.student.last_name}".strip(),
                student_code=r.student.student_code, match_score=r.match_score, status=r.status,
                employer_response=r.employer_response, responded_at=r.responded_at, has_resume=r.generated_resume_id is not None,
            )
            for r in sorted(sub.students, key=lambda r: r.student.first_name)
        ],
    )


@router.get("/submissions", response_model=list[SubmissionOut], dependencies=[Depends(require_permission("placement.view"))])
def list_submissions(program_id: int | None = None, job_id: int | None = None, status: str | None = None, db: Session = Depends(get_db)):
    query = db.query(PlacementSubmission)
    if program_id:
        query = query.filter(PlacementSubmission.program_id == program_id)
    if job_id:
        query = query.filter(PlacementSubmission.job_id == job_id)
    rows = query.order_by(PlacementSubmission.id.desc()).limit(300).all()
    out = [_submission_out(r, db) for r in rows]
    if status:
        out = [s for s in out if any(st.status.value == status for st in s.students)]
    return out


@router.patch("/submissions/students/{row_id}", response_model=SubmissionOut)
def update_submission_student(
    row_id: int, payload: SubmissionStudentUpdate, db: Session = Depends(get_db),
    user: User = Depends(require_permission("placement.manage")),
):
    """The TPO records the employer's reply (shortlisted / interview / selected / rejected...) and any note."""
    row = db.get(PlacementSubmissionStudent, row_id)
    if row is None:
        raise NotFoundError("Submission entry", row_id)
    changed = False
    if payload.status is not None and payload.status != row.status:
        if payload.status not in RESPONSE_STATUSES:
            raise ValidationAppError("Choose one of: applied, shortlisted, interview, selected, rejected, withdrawn.")
        row.status = payload.status
        changed = True
    if payload.employer_response is not None:
        row.employer_response = payload.employer_response.strip() or None
        changed = True
    if changed:
        row.responded_at = _now() if (row.status != ApplicationStatus.APPLIED or row.employer_response) else None
        _sync_student_application(db, row.student_id, row.submission.job_id, row.status, row.employer_response)
        if row.student.user_id and payload.status is not None:
            notify_user(
                db, user_id=row.student.user_id, type_=NotificationType.SYSTEM,
                title=f"Update on your application: {row.status.value.title()}",
                body=f"{row.submission.job.job_title}" + (f" at {row.submission.job.company_name}" if row.submission.job.company_name else "") + f" - status is now {row.status.value}.",
                related_entity_type="job", related_entity_id=row.submission.job_id,
            )
    db.commit()
    db.refresh(row)
    return _submission_out(row.submission, db)


@router.post("/submissions/{submission_id}/resend", response_model=SubmissionOut)
def resend_submission(
    submission_id: int, payload: ResendIn, db: Session = Depends(get_db), user: User = Depends(require_permission("placement.manage")),
):
    """Sends again an e-mail that could not be delivered the first time (optionally to a corrected address)."""
    sub = db.get(PlacementSubmission, submission_id)
    if sub is None:
        raise NotFoundError("Submission", submission_id)
    if sub.channel != SubmissionChannel.EMAIL or sub.email_status != "failed":
        raise ValidationAppError("Only an e-mail that could not be delivered can be sent again.")
    to = (payload.employer_email or sub.employer_email or "").strip()
    if not EMAIL_RE.match(to):
        raise ValidationAppError("Enter a valid employer e-mail address.")
    storage = get_storage()
    attachments, students = [], []
    for row in sub.students:
        resume = _latest_pdf(db, row.student_id)  # the student's newest resume, in case it was regenerated meanwhile
        if resume is None:
            raise ValidationAppError(f"{row.student.first_name} {row.student.last_name} has no generated resume to attach.")
        s = row.student
        students.append(s)
        attachments.append((f"{_safe(s.first_name + '_' + s.last_name)}_Resume.pdf", storage.read_bytes(resume.file_asset.storage_path), "application/pdf"))
        row.generated_resume_id = resume.id
    text, html = _email_body(sub.job, sub.job_target, students, user, sub.message, sub.program.name)
    if send_email(to=to, subject=sub.subject or f"IICT candidates for {sub.job.job_title}", body=text, html_body=html, attachments=attachments, inline_images=_logo(), reply_to=user.email):
        sub.email_status, sub.email_error, sub.employer_email, sub.employer_contact_email = "sent", None, to, to
        for row in sub.students:
            if row.student.user_id:
                notify_user(
                    db, user_id=row.student.user_id, type_=NotificationType.SYSTEM, title="Your profile was shared with an employer",
                    body=f"Training & Placement e-mailed your resume for {sub.job.job_title}" + (f" at {sub.job.company_name}." if sub.job.company_name else "."),
                    related_entity_type="job", related_entity_id=sub.job_id,
                )
        if sub.employer_company_id:
            company = db.get(Company, sub.employer_company_id)
            if company is not None:
                company.contact_email = to
    else:
        sub.email_error = notifications.last_error or "The e-mail service did not accept the message."
        sub.employer_email = to
    db.commit()
    db.refresh(sub)
    return _submission_out(sub, db)


@router.delete("/submissions/{submission_id}", response_model=dict)
def delete_submission(submission_id: int, db: Session = Depends(get_db), user: User = Depends(require_permission("placement.manage"))):
    """Removes a mistaken record (an e-mail that was already sent cannot be recalled)."""
    sub = db.get(PlacementSubmission, submission_id)
    if sub is None:
        raise NotFoundError("Submission", submission_id)
    for r in sub.students:
        app = db.query(StudentJobApplication).filter(
            StudentJobApplication.student_id == r.student_id, StudentJobApplication.job_id == sub.job_id
        ).one_or_none()
        if app is not None and app.status == ApplicationStatus.APPLIED:
            app.status = ApplicationStatus.RECOMMENDED
            app.applied_at = None
    db.delete(sub)
    db.commit()
    return {"ok": True}

