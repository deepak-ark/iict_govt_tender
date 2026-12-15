"""AI-suggested opportunities: for a student's programme and prioritised target roles, ask the AI (DeepSeek, via the
gateway) which entry-level opportunities exist for them - role profile, what it needs, the kinds of studios and
companies that hire for it.

A language model cannot browse the web, so this never claims a live posting: the application link is a *search* on
a job board for that role, and no company/URL is invented. Real postings still come from the scraped job sources
(services/job_extraction.py); both end up in the same `jobs` table and are ranked by the same matcher.
"""
import hashlib
import json
from datetime import datetime, timedelta, timezone
from urllib.parse import quote_plus

from sqlalchemy.orm import Session

from app.core.logging import logger
from app.models.ai import AIJobKind, AIJobRecord, AIJobStatus
from app.models.placement import ApplicationStatus, EmploymentType, Job, JobSkill, StudentJobApplication
from app.models.program import ProgramSkill
from app.models.student import StudentProfile
from app.schemas.job import SuggestionResult
from app.services.ai.gateway import AIGateway
from app.services.employer_capture import capture_for_job
from app.services.career_roles import available_roles_for, selected_roles_for

SOURCE = "ai_suggestion"
FRESH_FOR = timedelta(days=7)
MAX_ROLES = 3
PER_ROLE = 2

SYSTEM_PROMPT = """You are a placement advisor for an Indian institute that trains students in animation, VFX, \
game design and related creative-tech fields. Given a student's programme and the target roles they have \
prioritised, list realistic ENTRY-LEVEL opportunities (internship, trainee, junior, fresher) for each role. \
You cannot browse the internet, so do NOT invent specific job postings, company vacancies or URLs. \
Describe the opportunity profile, and name only well-known types or real, established employers that typically \
hire for the role. Return ONLY a JSON object: {"opportunities": [ { \
"target_role": str (exactly one of the target roles given), \
"job_title": str (a realistic entry-level title for that role), \
"summary": str (2 sentences: what the person does and why it suits a fresher from this programme), \
"employment_type": "full_time"|"internship"|"contract", \
"experience_required": str (e.g. "Fresher", "0-1 years"), \
"work_mode": "office"|"hybrid"|"remote"|null, \
"required_skills": [str] (3-6 skills), "preferred_skills": [str] (2-4 skills), \
"typical_employers": [str] (3-6 specific, real, named companies that hire for this role, e.g. "Ubisoft India" - company names only, no generic types or descriptions) } ]}. \
For required_skills and preferred_skills use the exact names from the programme skill list whenever one fits."""


def _search_url(title: str) -> str:
    return f"https://www.linkedin.com/jobs/search/?keywords={quote_plus(title)}&location=India"


def _hash(program_id: int | None, role: str, title: str) -> str:
    return hashlib.sha256(f"ai|{program_id}|{role.strip().lower()}|{title.strip().lower()}".encode("utf-8")).hexdigest()


def _fresh_roles(db: Session, program_id: int | None, roles: list[str]) -> set[str]:
    cutoff = (datetime.now(timezone.utc) - FRESH_FOR).isoformat()
    rows = db.query(Job.suggested_role).filter(
        Job.source == SOURCE, Job.program_id == program_id, Job.suggested_role.in_(roles), Job.last_seen_at >= cutoff,
    ).distinct().all()
    return {r[0] for r in rows}


def suggest_for_student(db: Session, student: StudentProfile, *, force: bool = False) -> SuggestionResult:
    program = student.program
    roles = (selected_roles_for(student) or available_roles_for(student))[:MAX_ROLES]
    if program is None or not roles:
        return SuggestionResult(error="Choose your target job roles first - opportunities are suggested for them.")
    return suggest_for_roles(db, program, roles, force=force, ref=f"opportunities:{student.id}")


def suggest_for_roles(db: Session, program, roles: list[str], *, force: bool = False, ref: str = "opportunities") -> SuggestionResult:
    """Used for a student's own roles and, by the TPO's AI Job Finder, for a programme's job targets."""
    fresh = set() if force else _fresh_roles(db, program.id, roles)
    todo = [r for r in roles if r not in fresh]
    if not todo:
        return SuggestionResult(roles=roles, skipped_fresh=sorted(fresh))

    program_skills = sorted({ps.skill.name for ps in db.query(ProgramSkill).filter(ProgramSkill.program_id == program.id)})
    gateway = AIGateway()
    ai_job = AIJobRecord(
        kind=AIJobKind.JOB_MATCHING, status=AIJobStatus.PROCESSING, provider=gateway.provider.code,
        model=getattr(gateway.provider, "model", "unknown"), input_ref=ref,
    )
    db.add(ai_job)
    db.flush()

    user_prompt = (
        f"PROGRAMME: {program.name}\n"
        f"TARGET ROLES (highest priority first): {json.dumps(todo)}\n"
        f"PROGRAMME SKILL LIST: {json.dumps(program_skills)}\n"
        f"Give {PER_ROLE} different entry-level opportunities for EACH target role."
    )
    try:
        result, meta = gateway.complete_json_with_meta(SYSTEM_PROMPT, user_prompt, max_tokens=3500)
        ai_job.status = AIJobStatus.SUCCEEDED
        ai_job.duration_ms = meta.duration_ms
    except Exception as exc:  # noqa: BLE001
        ai_job.status = AIJobStatus.FAILED
        ai_job.error_message = str(exc)[:2000]
        db.commit()
        logger.bind(ref=ref).error("opportunity_suggestion_failed: {}", exc)
        return SuggestionResult(roles=roles, error="The AI service could not be reached just now. Please try again in a moment.")

    skill_ids = {ps.skill.name.strip().lower(): ps.skill_id for ps in db.query(ProgramSkill).filter(ProgramSkill.program_id == program.id)}
    by_lower = {r.lower(): r for r in todo}
    now = datetime.now(timezone.utc).isoformat()
    generated = 0

    # A refresh replaces the earlier suggestions for these roles (ones any student already acted on are kept);
    # anything the AI repeats is switched back on by the upsert below.
    acted_on = db.query(StudentJobApplication.job_id).filter(StudentJobApplication.status != ApplicationStatus.RECOMMENDED)
    db.query(Job).filter(
        Job.source == SOURCE, Job.program_id == program.id, Job.suggested_role.in_(todo), Job.id.notin_(acted_on),
    ).update({Job.is_active: False}, synchronize_session=False)

    for item in result.get("opportunities", []):
        try:
            role = by_lower.get(str(item.get("target_role") or "").strip().lower())
            title = str(item.get("job_title") or "").strip()[:200]
            if not role or not title:
                continue
            ext_hash = _hash(program.id, role, title)
            job = db.query(Job).filter(Job.external_id_hash == ext_hash).one_or_none()

            emp = str(item.get("employment_type") or "").strip().lower()
            employers = item.get("typical_employers") or []
            values = dict(
                program_id=program.id, job_title=title, source=SOURCE, is_active=True, last_seen_at=now,
                suggested_role=role, job_target=role, description=str(item.get("summary") or "")[:1500],
                location="India", work_mode=item.get("work_mode") if item.get("work_mode") in ("office", "hybrid", "remote") else None,
                employment_type=EmploymentType(emp) if emp in (e.value for e in EmploymentType) else None,
                experience_required=(str(item.get("experience_required") or "Fresher"))[:80],
                typical_employers=", ".join(str(e) for e in employers)[:400] or None,
                application_url=_search_url(title),
            )
            if job is None:
                job = Job(external_id_hash=ext_hash, **values)
                db.add(job)
                db.flush()
                generated += 1
            else:
                for k, v in values.items():
                    setattr(job, k, v)
                db.query(JobSkill).filter(JobSkill.job_id == job.id).delete()
                generated += 1

            capture_for_job(db, job)  # the named employers become employer records linked to this opening
            for names, required in ((item.get("required_skills") or [], True), (item.get("preferred_skills") or [], False)):
                for name in names:
                    name = str(name).strip()
                    if name:
                        db.add(JobSkill(
                            job_id=job.id, skill_id=skill_ids.get(name.lower()), skill_name_raw=name[:120],
                            is_required=required, importance=1.0 if required else 0.5,
                        ))
        except Exception as exc:  # noqa: BLE001 - one malformed item must not drop the rest
            logger.bind(ref=ref).warning("opportunity_item_failed: {}", exc)

    ai_job.output_ref = json.dumps({"generated": generated, "roles": todo})
    db.commit()
    return SuggestionResult(generated=generated, roles=roles, skipped_fresh=sorted(fresh))
