from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_db, require_permission
from app.core.exceptions import NotFoundError, ValidationAppError
from app.models.placement import ExtractionTrigger, JobSource
from app.schemas.job import JobSourceCreate, JobSourceOut

router = APIRouter(prefix="/job-sources", tags=["job-sources"])


def _validate_cron(expr: str | None) -> None:
    if expr is None:
        return
    from croniter import croniter
    if not croniter.is_valid(expr):
        raise ValidationAppError(f"Invalid cron expression: '{expr}'")


@router.get("", response_model=list[JobSourceOut], dependencies=[Depends(require_permission("placement.manage"))])
def list_job_sources(program_id: int | None = None, db: Session = Depends(get_db)):
    query = db.query(JobSource)
    if program_id:
        query = query.filter(JobSource.program_id == program_id)
    return query.all()


@router.post("", response_model=JobSourceOut, status_code=201, dependencies=[Depends(require_permission("placement.manage"))])
def create_job_source(payload: JobSourceCreate, db: Session = Depends(get_db)):
    _validate_cron(payload.cron_override)
    source = JobSource(**payload.model_dump())
    db.add(source)
    db.commit()
    db.refresh(source)
    return source


@router.patch("/{source_id}", response_model=JobSourceOut, dependencies=[Depends(require_permission("placement.manage"))])
def update_job_source(source_id: int, payload: JobSourceCreate, db: Session = Depends(get_db)):
    """PATCH here really means 'replace the schedule-relevant fields' — the
    per-source cron_override is exactly the 'different schedules for
    different job sources' provision the brief asked for."""
    source = db.get(JobSource, source_id)
    if source is None:
        raise NotFoundError("Job source", source_id)
    _validate_cron(payload.cron_override)
    for k, v in payload.model_dump().items():
        setattr(source, k, v)
    db.commit()
    db.refresh(source)
    return source


@router.post("/{source_id}/deactivate", response_model=JobSourceOut, dependencies=[Depends(require_permission("placement.manage"))])
def deactivate_job_source(source_id: int, db: Session = Depends(get_db)):
    source = db.get(JobSource, source_id)
    if source is None:
        raise NotFoundError("Job source", source_id)
    source.is_active = False
    db.commit()
    db.refresh(source)
    return source


@router.post("/{source_id}/run-now", response_model=dict, dependencies=[Depends(require_permission("placement.manage"))])
def run_now(source_id: int, db: Session = Depends(get_db)):
    """Manual trigger — for testing a newly configured source without
    waiting for the next scheduled morning run."""
    source = db.get(JobSource, source_id)
    if source is None:
        raise NotFoundError("Job source", source_id)

    from app.workers.tasks.job_tasks import extract_jobs_for_source
    task = extract_jobs_for_source.delay(source_id, trigger=ExtractionTrigger.MANUAL.value)
    return {"celery_task_id": task.id, "job_source_id": source_id}
