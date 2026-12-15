"""Database-driven Celery Beat scheduler.

Requirement #4/#6 from the brief: job extraction runs every morning by
default, but the frequency and time must be configurable at runtime, per
source, without a redeploy. Stock Celery Beat only reads a static
`beat_schedule` dict from code — this subclass rebuilds the schedule from
the database (system_config for the default cron, job_sources.cron_override
per source) every UPDATE_INTERVAL, so an admin's PATCH to the scheduler API
takes effect on the next beat tick.

Run with: celery -A app.workers.celery_app beat --scheduler app.workers.scheduler:DatabaseScheduler
"""
from datetime import datetime, timedelta

from celery.beat import ScheduleEntry, Scheduler
from celery.schedules import crontab

from app.core.config import settings
from app.core.logging import logger

DEFAULT_CRON_CONFIG_KEY = "job_extraction.default_cron"
JOB_EXTRACTION_TASK = "app.workers.tasks.job_tasks.extract_jobs_for_source"
JOB_FINDER_TASK = "app.workers.tasks.job_finder_tasks.fetch_all_programs_task"
JOB_FINDER_CRON_CONFIG_KEY = "job_finder.cron"


def _parse_cron(expr: str) -> crontab | None:
    parts = expr.split()
    if len(parts) != 5:
        return None
    minute, hour, dom, month, dow = parts
    return crontab(minute=minute, hour=hour, day_of_month=dom, month_of_year=month, day_of_week=dow)


class DatabaseScheduler(Scheduler):
    UPDATE_INTERVAL = timedelta(seconds=30)

    def __init__(self, *args, **kwargs):
        self._schedule: dict[str, ScheduleEntry] = {}
        self._db_synced_at: datetime | None = None
        Scheduler.__init__(self, *args, **kwargs)

    def setup_schedule(self):
        self.sync()

    def _build_schedule_from_db(self) -> dict[str, ScheduleEntry]:
        # Imported lazily: the beat process boots this module before Celery's
        # app context (and therefore SQLAlchemy engine) is fully configured.
        from app.db.session import SessionLocal
        from app.models.placement import JobSource
        from app.models.system import SystemConfig

        entries: dict[str, ScheduleEntry] = {}
        db = SessionLocal()
        try:
            config_row = db.query(SystemConfig).filter(SystemConfig.key == DEFAULT_CRON_CONFIG_KEY).one_or_none()
            default_cron_expr = config_row.value if config_row else settings.DEFAULT_JOB_EXTRACTION_CRON

            sources = db.query(JobSource).filter(JobSource.is_active.is_(True)).all()
            for source in sources:
                cron_expr = source.cron_override or default_cron_expr
                schedule = _parse_cron(cron_expr)
                if schedule is None:
                    logger.bind(job_source_id=source.id, cron=cron_expr).warning(
                        "invalid_cron_expression_skipped"
                    )
                    continue
                name = f"job-extraction-source-{source.id}"
                entries[name] = ScheduleEntry(
                    name=name,
                    task=JOB_EXTRACTION_TASK,
                    schedule=schedule,
                    args=(source.id,),
                    kwargs={"trigger": "scheduled"},
                    app=self.app,
                )

            # The AI Job Finder's nightly refresh of every programme's job targets (midnight IST unless changed).
            finder_row = db.query(SystemConfig).filter(SystemConfig.key == JOB_FINDER_CRON_CONFIG_KEY).one_or_none()
            finder_schedule = _parse_cron(finder_row.value if finder_row else settings.JOB_FINDER_CRON)
            if finder_schedule is not None:
                entries["job-finder-nightly"] = ScheduleEntry(
                    name="job-finder-nightly", task=JOB_FINDER_TASK, schedule=finder_schedule,
                    kwargs={"trigger": "scheduled"}, app=self.app,
                )
        finally:
            db.close()
        return entries

    def sync(self):
        try:
            self._schedule = self._build_schedule_from_db()
            self._db_synced_at = datetime.utcnow()
            logger.debug("beat_schedule_synced: {} active job sources", len(self._schedule))
        except Exception as exc:  # noqa: BLE001 - beat must keep ticking even if a sync fails
            logger.error("beat_schedule_sync_failed: {}", exc)

    def get_schedule(self) -> dict[str, ScheduleEntry]:
        if self._db_synced_at is None or (datetime.utcnow() - self._db_synced_at) > self.UPDATE_INTERVAL:
            self.sync()
        return self._schedule

    def set_schedule(self, schedule: dict[str, ScheduleEntry]) -> None:
        self._schedule = schedule

    schedule = property(get_schedule, set_schedule)
