"""AI Job Finder: for each programme, fetch openings that match its job targets (the roles listed under Career
Opportunities) and keep them in `jobs`, tagged with the programme and the job target.

Order of preference for each programme: live results from the configured search APIs (Adzuna / Jooble); if no
provider is configured or a provider returns nothing for a target, the AI (DeepSeek) writes entry-level opportunity
profiles for that target instead (see opportunity_ai.py - those link to portal searches, never invent postings).
"""
from dataclasses import dataclass
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.core.logging import logger
from app.models.placement import Company, EmploymentType, Job, JobFinderRun, PlacementSubmission
from app.models.program import Program
from app.services.career_roles import roles_for_program
from app.services.job_providers import RawOpening, configured_providers, search_role
from app.services.opportunity_ai import suggest_for_roles


@dataclass
class FinderResult:
    run_id: int
    status: str
    targets: int
    new: int
    updated: int
    providers: list[str]
    error: str | None


def _company(db: Session, name: str) -> Company:
    company = db.query(Company).filter(Company.name == name[:200]).one_or_none()
    if company is None:
        company = Company(name=name[:200])
        db.add(company)
        db.flush()
    return company


def _upsert_live(db: Session, program: Program, role: str, opening: RawOpening, now: str) -> bool:
    """Returns True when the opening is new."""
    ext_hash = opening.hash(program.id)
    job = db.query(Job).filter(Job.external_id_hash == ext_hash).one_or_none()
    emp = EmploymentType(opening.employment_type) if opening.employment_type in (e.value for e in EmploymentType) else None
    values = dict(
        company_id=_company(db, opening.company).id, program_id=program.id, job_target=role, job_title=opening.title[:200],
        description=opening.description[:4000], location=(opening.location or "")[:150] or None, employment_type=emp,
        posted_at=(opening.posted_at or "")[:80] or None, application_url=opening.url[:500], source=opening.provider,
        salary_min=opening.salary_min, salary_max=opening.salary_max, is_active=True, last_seen_at=now,
        typical_employers=opening.attribution,
    )
    if job is None:
        db.add(Job(external_id_hash=ext_hash, **values))
        return True
    for k, v in values.items():
        setattr(job, k, v)
    return False


def _retire_unseen(db: Session, program: Program, role: str, providers: list[str], started: str) -> None:
    """A live opening a provider no longer lists is switched off - unless the TPO already submitted students to it."""
    db.query(Job).filter(
        Job.program_id == program.id, Job.job_target == role, Job.source.in_(providers),
        Job.last_seen_at < started, Job.id.notin_(db.query(PlacementSubmission.job_id)),
    ).update({Job.is_active: False}, synchronize_session=False)


def fetch_for_program(db: Session, program: Program, *, trigger: str = "manual", force: bool = False) -> FinderResult:
    started = datetime.now(timezone.utc).isoformat()
    roles = roles_for_program(program)
    run = JobFinderRun(program_id=program.id, trigger=trigger, started_at=started, targets_searched=len(roles))
    db.add(run)
    db.commit()
    db.refresh(run)

    providers = configured_providers()
    errors: list[str] = []
    new = updated = 0
    used_ai = False
    try:
        for role in roles:
            found = 0
            if providers:
                openings, errs = search_role(role, providers)
                errors.extend(errs)
                for opening in openings:
                    if _upsert_live(db, program, role, opening, started):
                        new += 1
                    else:
                        updated += 1
                    found += 1
                if found:
                    _retire_unseen(db, program, role, providers, started)
                    db.commit()
            if not found:
                result = suggest_for_roles(db, program, [role], force=force, ref=f"job-finder:{program.id}")
                used_ai = True
                new += result.generated
                if result.error:
                    errors.append(f"{role}: {result.error}")
        run.status = "failed" if errors and not (new or updated) else "partial" if errors else "success"
        run.error_message = "; ".join(errors)[:2000] or None
    except Exception as exc:  # noqa: BLE001 - record the failure on the run, never crash the nightly batch
        db.rollback()
        run.status = "failed"
        run.error_message = str(exc)[:2000]
        logger.bind(program_id=program.id).error("job_finder_failed: {}", exc)
    run.providers = ",".join(providers + (["ai"] if used_ai or not providers else [])) or "ai"
    run.jobs_new, run.jobs_updated = new, updated
    run.finished_at = datetime.now(timezone.utc).isoformat()
    db.commit()
    try:  # employers of this programme's openings: find their website contacts (done after the run is recorded, so the screen is not kept waiting; an opening is listed once a contact e-mail is known)
        from app.services.employer_enrichment import enrich_program_companies

        enrich_program_companies(db, program.id)
    except Exception as exc:  # noqa: BLE001
        logger.bind(program_id=program.id).warning("employer_enrichment_skipped: {}", exc)
    return FinderResult(run.id, run.status, len(roles), new, updated, providers, run.error_message)


def fetch_all_programs(db: Session, *, trigger: str = "scheduled") -> list[FinderResult]:
    """The nightly run: every published programme that has job targets."""
    results = []
    for program in db.query(Program).order_by(Program.id).all():
        if roles_for_program(program):
            results.append(fetch_for_program(db, program, trigger=trigger))
    return results
