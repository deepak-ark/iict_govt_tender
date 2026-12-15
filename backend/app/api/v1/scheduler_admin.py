from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_db, require_permission
from app.core.config import settings
from app.core.exceptions import ValidationAppError
from app.models.system import SystemConfig
from app.schemas.job import SchedulerConfigOut, SchedulerConfigUpdate
from app.workers.scheduler import DEFAULT_CRON_CONFIG_KEY

router = APIRouter(prefix="/scheduler", tags=["scheduler"])


@router.get("/config", response_model=SchedulerConfigOut, dependencies=[Depends(require_permission("placement.manage"))])
def get_scheduler_config(db: Session = Depends(get_db)):
    row = db.query(SystemConfig).filter(SystemConfig.key == DEFAULT_CRON_CONFIG_KEY).one_or_none()
    return SchedulerConfigOut(
        default_cron=row.value if row else settings.DEFAULT_JOB_EXTRACTION_CRON,
        timezone=settings.SCHEDULER_TIMEZONE,
    )


@router.put("/config", response_model=SchedulerConfigOut, dependencies=[Depends(require_permission("placement.manage"))])
def update_scheduler_config(payload: SchedulerConfigUpdate, db: Session = Depends(get_db)):
    """Changes here take effect on Celery Beat's next re-sync (<=30s, see
    app.workers.scheduler.DatabaseScheduler) — no redeploy, no restart.
    This is 'the provision to plan when extraction runs' the brief asked for."""
    from croniter import croniter
    if not croniter.is_valid(payload.default_cron):
        raise ValidationAppError(f"Invalid cron expression: '{payload.default_cron}'")

    row = db.query(SystemConfig).filter(SystemConfig.key == DEFAULT_CRON_CONFIG_KEY).one_or_none()
    if row is None:
        row = SystemConfig(key=DEFAULT_CRON_CONFIG_KEY, value=payload.default_cron, description="Default cron for job-source extraction; per-source cron_override takes priority when set.")
        db.add(row)
    else:
        row.value = payload.default_cron
    db.commit()
    return SchedulerConfigOut(default_cron=payload.default_cron, timezone=settings.SCHEDULER_TIMEZONE)
