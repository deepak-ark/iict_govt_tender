"""Resume upload -> AI extraction -> automatic profile fill.

Product decision (supersedes the earlier "student reviews every suggestion"
flow): extraction results are applied to the profile automatically, with no
review or confirmation step. Scalar fields are overwritten, and list entries
that duplicate an existing one (same natural key) replace it in place rather
than piling up a second copy. The field-level diff is still computed and
stored on the extraction row, purely as an audit of what the resume changed.
"""
import json
import re
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timezone
from typing import Any

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.logging import logger
from app.models.ai import AIJobKind, AIJobRecord, AIJobStatus, ExtractionReviewStatus, ResumeExtraction
from app.models.program import Skill
from app.models.student import (
    Certification, ProficiencyLevel, SkillKind, StudentAward, StudentEducation, StudentExperience,
    StudentProfile, StudentProject, StudentSkill, MAX_EXPERIENCE_DESC_CHARS,
)
from app.services.ai.gateway import AIGateway
from app.services.locations import complete_location
from app.core.time import today_ist

SYSTEM_PROMPT = """You are a resume parser for an animation/VFX/game-design institute's \
placement platform. Extract structured data from the candidate's resume text. \
Return ONLY a single JSON object with this exact shape (omit fields you cannot find, \
never invent data, use null for unknown scalars and [] for unknown lists):

{
  "personal": {"first_name": str, "last_name": str, "phone": str, "professional_email": str,
               "city": str, "state": str, "country": str,
               "linkedin_url": str, "github_url": str, "portfolio_url": str},
  "professional_summary": str,
  "education": [{"qualification": str, "stream": str, "institution": str,
                 "university_or_board": str, "completion_month": "YYYY-MM", "grade": str}],
  "software_skills": [{"name": str, "proficiency": "beginner|intermediate|advanced|expert", "confidence": 0.0}],
  "projects": [{"title": str, "description": str, "tools": str, "project_url": str, "project_date": "YYYY-MM", "confidence": 0.0}],
  "experience": [{"title": str, "organization": str, "employment_type": "internship|full_time|contract",
                  "start_month": "YYYY-MM", "end_month": "YYYY-MM", "description": str}],
  "certifications": [{"name": str, "issuing_organization": str, "credential_id": str,
                       "issue_date": "YYYY-MM-DD", "credential_url": str}],
  "awards": [{"title": str, "issuer": str, "award_date": "YYYY-MM-DD", "description": str}]
}

Keep the lists short - leave out everything beyond these limits: \
"education": only the 2 HIGHEST qualifications (e.g. a master's and a bachelor's; the highest level first); \
"projects", "experience", "certifications" and "awards": only the 2 MOST RECENT of each; \
"software_skills": only the 5 most important/latest software or tools, in the order the resume lists them. \
Judge recency by the dates written on the resume (a current/ongoing role is the most recent); when an entry has \
no date, rely on the order of the resume. "project_date" is the month a project was done or finished, only if the \
resume states it. \
Location: "city" is where the candidate currently lives. If the resume gives only a city, still fill "state" and \
"country" for that city (e.g. "Pune" -> state "Maharashtra", country "India"). Use the full official state / union \
territory name (not an abbreviation), the common English country name (e.g. "India", "United States"), and the \
current official city name (e.g. "Bengaluru", "Mumbai", "Gurugram")."""


@dataclass
class FieldDiff:
    field: str
    current: Any
    suggested: Any
    action: str  # "fill_empty" | "conflict" | "unchanged"


@dataclass
class ListDiff:
    section: str
    new_items: list[dict] = field(default_factory=list)


@dataclass
class ExtractionDiff:
    fields: list[FieldDiff]
    lists: list[ListDiff]


SCALAR_FIELD_MAP = {
    "first_name": ("personal", "first_name"),
    "last_name": ("personal", "last_name"),
    "phone": ("personal", "phone"),
    "professional_email": ("personal", "professional_email"),
    "city": ("personal", "city"),
    "state": ("personal", "state"),
    "country": ("personal", "country"),
    "linkedin_url": ("personal", "linkedin_url"),
    "portfolio_url": ("personal", "portfolio_url"),
    "professional_summary": (None, "professional_summary"),
}

LIST_SECTIONS = ["education", "software_skills", "projects", "experience", "certifications", "awards"]


# What an upload keeps of each list - anything beyond is ignored. Education keeps the HIGHEST qualifications, the
# dated lists keep the LATEST, and software skills keep the first few the resume lists.
LIMITS = {
    "education": 2,
    "projects": 2,
    "experience": 2,
    "certifications": 2,
    "awards": 2,
    "software_skills": 5,
}
MAX_RECENT = 2  # kept for callers that ask for a different cap on the dated lists
# Sections capped to the latest entries, with the date fields that say how recent an entry is.
_RECENCY_FIELDS = {
    "experience": ("end_month", "start_month"),
    "projects": ("project_date", "end_month", "start_month"),
    "certifications": ("issue_date",),
    "awards": ("award_date",),
}
_PRESENT = {"present", "current", "ongoing", "now", "till date", "to date"}

# Education levels, highest first, matched against the qualification text.
_EDU_LEVELS: list[tuple[int, tuple[str, ...]]] = [
    (6, ("phd", "ph.d", "doctor", "d.phil")),
    (5, ("master", "m.tech", "mtech", "m.e", "m.sc", "msc", "m.a.", "m.com", "mca", "mba", "m.des", "m.arch", "m.s.", "pg ", "post graduate", "postgraduate", "post-graduate", "pgdm")),
    (4, ("bachelor", "b.tech", "btech", "b.e", "b.sc", "bsc", "b.a.", "b.com", "bca", "bba", "b.des", "b.arch", "b.s.", "b.voc", "undergraduate", "graduate", "degree", "honours", "hons")),
    (3, ("diploma", "polytechnic", "advanced diploma", "certificate course")),
    (2, ("12th", "xii", "hsc", "higher secondary", "intermediate", "senior secondary", "plus two", "+2", "class 12")),
    (1, ("10th", " x ", "ssc", "secondary", "matric", "class 10")),
]


def _edu_level(item: Any) -> int:
    if not isinstance(item, dict):
        return 0
    text = f" {_norm(item.get('qualification'))} "
    for level, words in _EDU_LEVELS:
        if any(w in text for w in words):
            return level
    return 0


def _recency(item: Any, fields: tuple[str, ...], ongoing_counts: bool) -> tuple[int, str]:
    """Sort key, bigger = more recent. Entries with no usable date sort after dated ones (and keep resume order)."""
    if not isinstance(item, dict):
        return (0, "")
    if ongoing_counts and (item.get("is_current") is True or _norm(item.get("end_month")) in _PRESENT):
        return (2, "9999-99")
    for name in fields:
        value = str(item.get(name) or "").strip()
        if re.match(r"^\d{4}", value):
            return (1, value[:7].ljust(7, "0"))
    return (0, "")


def limit_to_latest(extracted: dict, keep: int | None = None) -> dict:
    """Applies the upload limits (see LIMITS) to the extracted lists and drops the rest:
    education -> the 2 highest qualifications (highest level first; ties go to the later completion);
    projects / experience / certifications / awards -> the 2 most recent;
    software skills -> the first 5 listed.
    The sorts are stable, so undated entries stay in resume order. Edits and returns `extracted`."""
    limits = dict(LIMITS)
    if keep is not None:
        for name in _RECENCY_FIELDS:
            limits[name] = keep

    items = extracted.get("education")
    if isinstance(items, list) and len(items) > limits["education"]:
        ranked = sorted(items, key=lambda it: (_edu_level(it), str((it or {}).get("completion_month") or "")[:7]) if isinstance(it, dict) else (0, ""), reverse=True)
        extracted["education"] = ranked[: limits["education"]]

    for section, fields in _RECENCY_FIELDS.items():
        items = extracted.get(section)
        if isinstance(items, list) and len(items) > limits[section]:
            ranked = sorted(items, key=lambda it: _recency(it, fields, section == "experience"), reverse=True)
            extracted[section] = ranked[: limits[section]]

    skills = extracted.get("software_skills")
    if isinstance(skills, list) and len(skills) > limits["software_skills"]:
        extracted["software_skills"] = skills[: limits["software_skills"]]
    return extracted


def _complete_personal_location(extracted: dict) -> None:
    """A resume that names only the city still sets State and Country (see services/locations.py)."""
    personal = extracted.get("personal")
    if isinstance(personal, dict):
        complete_location(personal)


def _compute_diff(student: StudentProfile, extracted: dict) -> ExtractionDiff:
    field_diffs: list[FieldDiff] = []
    for profile_attr, (group, key) in SCALAR_FIELD_MAP.items():
        source = extracted.get(group, {}) if group else extracted
        suggested = (source or {}).get(key) if isinstance(source, dict) else None
        current = getattr(student, profile_attr, None)
        if not suggested:
            continue
        if current:
            action = "unchanged" if str(current).strip() == str(suggested).strip() else "conflict"
        else:
            action = "fill_empty"
        if action != "unchanged":
            field_diffs.append(FieldDiff(field=profile_attr, current=current, suggested=suggested, action=action))

    list_diffs: list[ListDiff] = []
    for section in LIST_SECTIONS:
        items = extracted.get(section) or []
        if items:
            list_diffs.append(ListDiff(section=section, new_items=items))

    return ExtractionDiff(fields=field_diffs, lists=list_diffs)


def run_resume_extraction(
    db: Session, *, student: StudentProfile, resume_id: int, resume_text: str
) -> ResumeExtraction:
    """Synchronous core used by both the Celery task and (as a fallback) a
    direct API call. Always logs an ai_jobs row regardless of outcome."""
    gateway = AIGateway()
    ai_job = AIJobRecord(
        kind=AIJobKind.RESUME_EXTRACTION,
        status=AIJobStatus.PROCESSING,
        provider=gateway.provider.code,
        model=getattr(gateway.provider, "model", "unknown"),
        input_ref=str(resume_id),
    )
    db.add(ai_job)
    db.flush()

    try:
        extracted, meta = gateway.complete_json_with_meta(
            SYSTEM_PROMPT, f"RESUME TEXT:\n\n{resume_text[:12000]}", max_tokens=3000
        )
        ai_job.status = AIJobStatus.SUCCEEDED
        ai_job.duration_ms = meta.duration_ms
    except Exception as exc:  # noqa: BLE001 - must still persist the failure
        ai_job.status = AIJobStatus.FAILED
        ai_job.error_message = str(exc)[:2000]
        db.flush()
        logger.bind(resume_id=resume_id, student_id=student.id).error("resume_extraction_failed: {}", exc)
        raise

    limit_to_latest(extracted)
    _complete_personal_location(extracted)
    diff = _compute_diff(student, extracted)
    extraction = ResumeExtraction(
        student_id=student.id,
        resume_id=resume_id,
        ai_job_id=ai_job.id,
        extracted_json=json.dumps(extracted),
        diff_json=json.dumps(
            {"fields": [asdict(f) for f in diff.fields], "lists": [asdict(l) for l in diff.lists]}
        ),
        status=ExtractionReviewStatus.PENDING_REVIEW,
    )
    ai_job.output_ref = "pending"
    db.add(extraction)
    db.flush()
    ai_job.output_ref = str(extraction.id)

    logger.bind(student_id=student.id, resume_id=resume_id, extraction_id=extraction.id).info(
        "resume_extraction_succeeded: {} field suggestions, {} list sections",
        len(diff.fields), len(diff.lists),
    )
    return extraction


# ---- Automatic apply -------------------------------------------------------

_MONTH_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")


def _norm(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value or "").strip().lower())


def _same_title(a: Any, b: Any, min_len: int = 8) -> bool:
    """Equal ignoring case/spacing, or one is a substantial prefix/substring of
    the other — the model words the same project or certificate a little
    differently from one upload to the next ("Echoes of the Vault" vs
    "Echoes of the Vault - Unity puzzle game"), which must still count as the
    same entry. Not used for skills: "C" vs "C#" must stay distinct."""
    na, nb = _norm(a), _norm(b)
    if not na or not nb:
        return False
    return na == nb or (min(len(na), len(nb)) >= min_len and (na in nb or nb in na))


def _clip(model: Any, attr: str, value: Any) -> str | None:
    """Trimmed text cut to the column's length (resume text routinely overshoots
    String(n) limits, which MySQL strict mode rejects outright); None if blank."""
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    max_len = getattr(model, attr).property.columns[0].type.length
    return text[:max_len] if max_len else text


def _clip_to(text: str | None, limit: int) -> str | None:
    """Cuts already-clipped text to a tighter app-level limit than its column."""
    return text[:limit].rstrip() if text else text


def _month(value: Any) -> str | None:
    text = str(value or "").strip()
    return text if _MONTH_RE.match(text) else None


def _passing_month(value: Any) -> str | None:
    """An education completion month; a year later than this year (an expected graduation) is not stored."""
    text = _month(value)
    return None if text and int(text[:4]) > today_ist().year else text


def _to_date(value: Any) -> date | None:
    text = str(value or "").strip()
    for fmt in ("%Y-%m-%d", "%Y-%m", "%Y"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


def _set_present(row: Any, values: dict[str, Any]) -> None:
    """Overwrite only with values the resume actually provided — a blank in
    the extraction never wipes out something already on the profile."""
    for attr, value in values.items():
        if value is not None:
            setattr(row, attr, value)


def _prune(db: Session, before: list, kept: list, protect=lambda row: False) -> None:
    """A resume upload REPLACES the list: entries the student already had that the resume (after the upload limits) no
    longer carries are removed, so the profile ends up with just the limited set instead of piling old and new
    together. Nothing is removed unless the resume produced at least one entry for that section."""
    if not kept:
        return
    keep_ids = {id(r) for r in kept}
    for row in before:
        if id(row) not in keep_ids and not protect(row):
            db.delete(row)


def _apply_each(db: Session, section: str, items: list, handler) -> int:
    """One savepoint per item, so a single malformed entry is skipped instead
    of discarding everything else the resume produced."""
    applied = 0
    for item in items:
        if not isinstance(item, dict):
            continue
        try:
            with db.begin_nested():
                if handler(item):
                    applied += 1
        except Exception as exc:  # noqa: BLE001
            logger.warning("resume_apply_item_skipped: section={} error={}", section, exc)
    return applied


def _apply_scalars(student: StudentProfile, extracted: dict) -> list[str]:
    changed: list[str] = []
    for attr, (group, key) in SCALAR_FIELD_MAP.items():
        source = extracted.get(group) if group else extracted
        if not isinstance(source, dict):
            continue
        value = _clip(StudentProfile, attr, source.get(key))
        if value is None or value == getattr(student, attr, None):
            continue
        setattr(student, attr, value)
        changed.append(attr)
    return changed


def _apply_education(db: Session, student: StudentProfile, items: list) -> int:
    rows = list(student.education)
    before = list(rows)
    kept: list = []
    next_order = max((r.sort_order for r in rows), default=-1) + 1

    def handle(item: dict) -> bool:
        nonlocal next_order
        qualification = _clip(StudentEducation, "qualification", item.get("qualification"))
        if not qualification:
            return False
        institution = _clip(StudentEducation, "institution", item.get("institution"))
        # If either side doesn't name an institution, qualification alone is the
        # match; otherwise the names need only agree loosely ("Symbiosis
        # Institute" == "Symbiosis Institute, Pune"), since the model's wording drifts.
        row = next((
            r for r in rows if _same_title(r.qualification, qualification)
            and (not institution or not r.institution or _same_title(r.institution, institution, min_len=4))
        ), None)
        if row is None:
            row = StudentEducation(student_id=student.id, sort_order=next_order, qualification=qualification)
            next_order += 1
            db.add(row)
            rows.append(row)
        # qualification/institution are the match key — a case-insensitive hit
        # means "same entry", so keep the existing spelling rather than let
        # each re-upload flip the casing; only fill institution if it was blank.
        _set_present(row, {
            "institution": institution if not row.institution else None,
            "stream": _clip(StudentEducation, "stream", item.get("stream")),
            "university_or_board": _clip(StudentEducation, "university_or_board", item.get("university_or_board")),
            "completion_month": _passing_month(item.get("completion_month")),
            "grade": _clip(StudentEducation, "grade", item.get("grade")),
        })
        kept.append(row)
        return True

    applied = _apply_each(db, "education", items, handle)
    _prune(db, before, kept)
    return applied


def _apply_skills(db: Session, student: StudentProfile, items: list) -> int:
    rows = [s for s in student.skills if s.kind == SkillKind.SOFTWARE]
    before = list(rows)
    kept: list = []

    def name_of(row: StudentSkill) -> str:
        return row.skill.name if row.skill else (row.custom_name or "")

    def handle(item: dict) -> bool:
        name = _clip(StudentSkill, "custom_name", item.get("name"))
        if not name:
            return False
        try:
            proficiency = ProficiencyLevel(str(item.get("proficiency") or "").strip().lower())
        except ValueError:
            proficiency = None
        row = next((r for r in rows if _norm(name_of(r)) == _norm(name)), None)
        if row is None:
            master = db.query(Skill).filter(func.lower(Skill.name) == _norm(name), Skill.is_active.is_(True)).first()
            row = StudentSkill(
                student_id=student.id, kind=SkillKind.SOFTWARE, source="resume_ai",
                custom_name=None if master else name,
                proficiency=proficiency or ProficiencyLevel.BEGINNER,
            )
            if master:
                # Via the relationship (not skill_id) so name_of() can see it
                # and a repeated skill later in this same resume still dedupes.
                row.skill = master
            db.add(row)
            rows.append(row)
        elif proficiency:
            row.proficiency = proficiency
        kept.append(row)
        return True

    applied = _apply_each(db, "software_skills", items, handle)
    _prune(db, before, kept)
    return applied


def _apply_projects(db: Session, student: StudentProfile, items: list) -> int:
    rows = list(student.projects)
    before = list(rows)
    kept: list = []
    next_order = max((r.sort_order for r in rows), default=-1) + 1

    def title_of(row: StudentProject) -> str:
        return row.title_override or (row.program_project.title if row.program_project else "")

    def handle(item: dict) -> bool:
        nonlocal next_order
        title = _clip(StudentProject, "title_override", item.get("title"))
        if not title:
            return False
        row = next((r for r in rows if _same_title(title_of(r), title)), None)
        if row is None:
            row = StudentProject(student_id=student.id, sort_order=next_order, title_override=title)
            next_order += 1
            db.add(row)
            rows.append(row)
        _set_present(row, {
            "description": _clip(StudentProject, "description", item.get("description")),
            "tools": _clip(StudentProject, "tools", item.get("tools")),
            "project_url": _clip(StudentProject, "project_url", item.get("project_url")),
        })
        kept.append(row)
        return True

    applied = _apply_each(db, "projects", items, handle)
    _prune(db, before, kept, protect=lambda r: r.program_project_id is not None)
    return applied


def _apply_experience(db: Session, student: StudentProfile, items: list) -> int:
    rows = list(student.experience)
    before = list(rows)
    kept: list = []
    next_order = max((r.sort_order for r in rows), default=-1) + 1

    def handle(item: dict) -> bool:
        nonlocal next_order
        title = _clip(StudentExperience, "title", item.get("title"))
        organization = _clip(StudentExperience, "organization", item.get("organization"))
        if not title or not organization:
            return False
        row = next((r for r in rows if _norm(r.title) == _norm(title) and _norm(r.organization) == _norm(organization)), None)
        if row is None:
            row = StudentExperience(student_id=student.id, sort_order=next_order, title=title, organization=organization)
            next_order += 1
            db.add(row)
            rows.append(row)
        _set_present(row, {
            "employment_type": _clip(StudentExperience, "employment_type", item.get("employment_type")),
            "start_month": _month(item.get("start_month")),
            "end_month": _month(item.get("end_month")),
            "description": _clip_to(_clip(StudentExperience, "description", item.get("description")), MAX_EXPERIENCE_DESC_CHARS),
        })
        kept.append(row)
        return True

    applied = _apply_each(db, "experience", items, handle)
    _prune(db, before, kept)
    return applied


def _apply_certifications(db: Session, student: StudentProfile, items: list) -> int:
    rows = list(student.certifications)
    before = list(rows)
    kept: list = []

    def handle(item: dict) -> bool:
        name = _clip(Certification, "name", item.get("name"))
        if not name:
            return False
        row = next((r for r in rows if _same_title(r.name, name)), None)
        if row is None:
            row = Certification(student_id=student.id, name=name)
            db.add(row)
            rows.append(row)
        _set_present(row, {
            "issuing_organization": _clip(Certification, "issuing_organization", item.get("issuing_organization")),
            "credential_id": _clip(Certification, "credential_id", item.get("credential_id")),
            "issue_date": _to_date(item.get("issue_date")),
            "credential_url": _clip(Certification, "credential_url", item.get("credential_url")),
        })
        kept.append(row)
        return True

    applied = _apply_each(db, "certifications", items, handle)
    _prune(db, before, kept)
    return applied


def _apply_awards(db: Session, student: StudentProfile, items: list) -> int:
    rows = list(student.awards)
    before = list(rows)
    kept: list = []

    def handle(item: dict) -> bool:
        title = _clip(StudentAward, "title", item.get("title"))
        if not title:
            return False
        row = next((r for r in rows if _same_title(r.title, title)), None)
        if row is None:
            row = StudentAward(student_id=student.id, title=title)
            db.add(row)
            rows.append(row)
        _set_present(row, {
            "issuer": _clip(StudentAward, "issuer", item.get("issuer")),
            "award_date": _to_date(item.get("award_date")),
            "description": _clip(StudentAward, "description", item.get("description")),
        })
        kept.append(row)
        return True

    applied = _apply_each(db, "awards", items, handle)
    _prune(db, before, kept)
    return applied


_LIST_APPLIERS = {
    "education": _apply_education,
    "software_skills": _apply_skills,
    "projects": _apply_projects,
    "experience": _apply_experience,
    "certifications": _apply_certifications,
    "awards": _apply_awards,
}


def apply_extraction(db: Session, student: StudentProfile, extraction: ResumeExtraction) -> dict[str, int]:
    """Writes everything the resume yielded straight onto the profile — no
    review step. Caller commits. Returns per-section counts for logging."""
    extracted = limit_to_latest(json.loads(extraction.extracted_json))
    _complete_personal_location(extracted)
    summary = {"fields": len(_apply_scalars(student, extracted))}
    for section, apply_section in _LIST_APPLIERS.items():
        items = extracted.get(section)
        if isinstance(items, list):
            summary[section] = apply_section(db, student, items)
    extraction.status = ExtractionReviewStatus.ACCEPTED
    logger.bind(student_id=student.id, extraction_id=extraction.id).info("resume_extraction_applied: {}", summary)
    return summary


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()
