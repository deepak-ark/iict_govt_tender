"""Program-based job extraction: fetch a configured source link, pull the
main text out of the page, hand it to the AI gateway, and upsert the
resulting structured job postings — tagged to the source's program so
matching (app.services.matching) has something to match against.
"""
import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timezone

import httpx
from bs4 import BeautifulSoup
from sqlalchemy.orm import Session

from app.core.logging import logger
from app.models.ai import AIJobKind, AIJobRecord, AIJobStatus
from app.models.placement import Company, EmploymentType, Job, JobSkill, JobSource
from app.models.program import ProgramSkill
from app.services.ai.gateway import AIGateway

SYSTEM_PROMPT = """You extract job/internship postings from placement page text for an \
animation/VFX/game-design institute. The text may contain one posting or a list of many. \
Return ONLY a JSON object: {"jobs": [ { \
"company_name": str, "job_title": str, "description": str, "location": str, \
"work_mode": "office|hybrid|remote"|null, "employment_type": "full_time|internship|contract"|null, \
"experience_required": str|null, "salary_min": number|null, "salary_max": number|null, \
"posted_date": str|null, \
"application_url": str, "required_skills": [str], "preferred_skills": [str] } ] }. \
"posted_date" is however the page states when the posting went up (e.g. "3 days ago", "Posted \
Jan 5, 2026", "2026-01-05") — copy it verbatim, or null if the page doesn't say. \
If application_url is not explicit in the text, use the page's own URL (given below). \
Skip anything that is not an actual job/internship posting. Never invent a company or role."""


@dataclass
class JobExtractionOutcome:
    jobs_extracted: int
    jobs_new: int
    jobs_updated: int
    jobs_failed: int
    error_message: str | None


def _fetch_page_text(url: str, timeout: int = 30) -> str:
    headers = {"User-Agent": "IICT-Placement-Bot/1.0 (+placement@iict.example)"}
    response = httpx.get(url, headers=headers, timeout=timeout, follow_redirects=True)
    response.raise_for_status()
    soup = BeautifulSoup(response.text, "lxml")
    for tag in soup(["script", "style", "nav", "footer", "noscript"]):
        tag.decompose()
    text = soup.get_text(separator="\n")
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    return "\n".join(lines)[:15000]


def _job_hash(source_url: str, job_title: str, company_name: str) -> str:
    key = f"{source_url}|{job_title.strip().lower()}|{company_name.strip().lower()}"
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


def _get_or_create_company(db: Session, name: str) -> Company:
    company = db.query(Company).filter(Company.name == name).one_or_none()
    if company is None:
        company = Company(name=name)
        db.add(company)
        db.flush()
    return company


def run_job_extraction(db: Session, *, job_source: JobSource) -> JobExtractionOutcome:
    """Core extraction, called by the Celery task (scheduled or manual-run-now)
    and covered by the same retry policy as the AI gateway itself."""
    gateway = AIGateway()
    ai_job = AIJobRecord(
        kind=AIJobKind.JOB_EXTRACTION,
        status=AIJobStatus.PROCESSING,
        provider=gateway.provider.code,
        model=getattr(gateway.provider, "model", "unknown"),
        input_ref=str(job_source.id),
    )
    db.add(ai_job)
    db.flush()

    try:
        page_text = _fetch_page_text(job_source.url)
    except httpx.HTTPError as exc:
        ai_job.status = AIJobStatus.FAILED
        ai_job.error_message = f"fetch_failed: {exc}"[:2000]
        db.flush()
        logger.bind(job_source_id=job_source.id, url=job_source.url).error("job_source_fetch_failed: {}", exc)
        return JobExtractionOutcome(0, 0, 0, 0, f"Could not fetch {job_source.url}: {exc}")

    try:
        result, meta = gateway.complete_json_with_meta(
            SYSTEM_PROMPT,
            f"PAGE URL: {job_source.url}\n\nPAGE TEXT:\n\n{page_text}",
            max_tokens=4000,
        )
        ai_job.status = AIJobStatus.SUCCEEDED
        ai_job.duration_ms = meta.duration_ms
    except Exception as exc:  # noqa: BLE001
        ai_job.status = AIJobStatus.FAILED
        ai_job.error_message = str(exc)[:2000]
        db.flush()
        logger.bind(job_source_id=job_source.id).error("job_extraction_ai_failed: {}", exc)
        return JobExtractionOutcome(0, 0, 0, 0, str(exc))

    postings = result.get("jobs", [])
    new_count = updated_count = failed_count = 0

    # Skills configured for this program, for cheap raw-name -> skill_id linking.
    program_skill_ids = {
        ps.skill.name.strip().lower(): ps.skill_id
        for ps in db.query(ProgramSkill).filter(ProgramSkill.program_id == job_source.program_id)
    }

    for posting in postings:
        try:
            title = (posting.get("job_title") or "").strip()
            company_name = (posting.get("company_name") or "Unknown").strip()
            if not title:
                failed_count += 1
                continue

            company = _get_or_create_company(db, company_name)
            ext_hash = _job_hash(job_source.url, title, company_name)
            existing = db.query(Job).filter(Job.external_id_hash == ext_hash).one_or_none()

            employment_type = None
            raw_emp = (posting.get("employment_type") or "").strip().lower()
            if raw_emp in (e.value for e in EmploymentType):
                employment_type = EmploymentType(raw_emp)

            now = datetime.now(timezone.utc).isoformat()
            values = dict(
                company_id=company.id,
                job_source_id=job_source.id,
                program_id=job_source.program_id,
                job_title=title,
                description=(posting.get("description") or "")[:4000],
                location=posting.get("location"),
                work_mode=posting.get("work_mode"),
                employment_type=employment_type,
                experience_required=posting.get("experience_required"),
                salary_min=posting.get("salary_min"),
                salary_max=posting.get("salary_max"),
                posted_at=posting.get("posted_date"),
                application_url=posting.get("application_url") or job_source.url,
                is_active=True,
                last_seen_at=now,
            )

            if existing:
                for k, v in values.items():
                    setattr(existing, k, v)
                db.query(JobSkill).filter(JobSkill.job_id == existing.id).delete()
                job_row = existing
                updated_count += 1
            else:
                job_row = Job(external_id_hash=ext_hash, **values)
                db.add(job_row)
                db.flush()
                new_count += 1

            required = posting.get("required_skills") or []
            preferred = posting.get("preferred_skills") or []
            for skill_name, is_required in [(s, True) for s in required] + [(s, False) for s in preferred]:
                if not skill_name:
                    continue
                db.add(
                    JobSkill(
                        job_id=job_row.id,
                        skill_id=program_skill_ids.get(str(skill_name).strip().lower()),
                        skill_name_raw=str(skill_name)[:120],
                        is_required=is_required,
                        importance=1.0 if is_required else 0.5,
                    )
                )
        except Exception as exc:  # noqa: BLE001 - one bad posting must not sink the run
            failed_count += 1
            logger.bind(job_source_id=job_source.id).warning("job_posting_upsert_failed: {}", exc)

    ai_job.output_ref = json.dumps({"new": new_count, "updated": updated_count, "failed": failed_count})
    logger.bind(job_source_id=job_source.id, program_id=job_source.program_id).info(
        "job_extraction_completed: {} extracted, {} new, {} updated, {} failed",
        len(postings), new_count, updated_count, failed_count,
    )
    return JobExtractionOutcome(
        jobs_extracted=len(postings),
        jobs_new=new_count,
        jobs_updated=updated_count,
        jobs_failed=failed_count,
        error_message=None,
    )
