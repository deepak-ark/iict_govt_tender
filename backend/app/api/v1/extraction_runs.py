from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_db, require_permission
from app.models.placement import ExtractionRun
from app.schemas.job import ExtractionRunOut

router = APIRouter(prefix="/extraction-runs", tags=["extraction-runs"])


@router.get("", response_model=list[ExtractionRunOut], dependencies=[Depends(require_permission("placement.manage"))])
def list_extraction_runs(job_source_id: int | None = None, limit: int = 50, db: Session = Depends(get_db)):
    """The job-extraction log the brief asked for: execution time, source,
    counts (extracted/new/updated/failed), and errors — one row per run."""
    query = db.query(ExtractionRun).order_by(ExtractionRun.id.desc())
    if job_source_id:
        query = query.filter(ExtractionRun.job_source_id == job_source_id)
    return query.limit(limit).all()
