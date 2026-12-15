from datetime import datetime, timezone

from app.core.logging import logger
from app.db.session import SessionLocal
from app.models.placement import ExtractionRun, ExtractionRunStatus, ExtractionTrigger, JobSource
from app.services.job_extraction import run_job_extraction
from app.services.notifications import notify_admins_of_failure
from app.workers.celery_app import celery_app


@celery_app.task(
    name="app.workers.tasks.job_tasks.extract_jobs_for_source",
    bind=True,
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_backoff_max=600,
    max_retries=3,
    acks_late=True,
)
def extract_jobs_for_source(self, job_source_id: int, trigger: str = "scheduled"):
    """One run = one row in extraction_runs (the job-extraction log the
    client asked for). Retries transient failures up to 3x with backoff;
    a source that keeps failing gets flagged via consecutive_failure_count
    and an admin notification, rather than retried forever."""
    db = SessionLocal()
    started_at = datetime.now(timezone.utc).isoformat()
    run = ExtractionRun(
        job_source_id=job_source_id,
        trigger=ExtractionTrigger(trigger),
        status=ExtractionRunStatus.RUNNING,
        started_at=started_at,
        celery_task_id=self.request.id,
        retry_count=self.request.retries,
    )
    db.add(run)
    db.commit()
    db.refresh(run)

    source = db.get(JobSource, job_source_id)
    if source is None:
        run.status = ExtractionRunStatus.FAILED
        run.error_message = f"job_source {job_source_id} no longer exists"
        run.finished_at = datetime.now(timezone.utc).isoformat()
        db.commit()
        return

    try:
        outcome = run_job_extraction(db, job_source=source)
        run.jobs_extracted = outcome.jobs_extracted
        run.jobs_new = outcome.jobs_new
        run.jobs_updated = outcome.jobs_updated
        run.jobs_failed = outcome.jobs_failed
        run.status = (
            ExtractionRunStatus.FAILED if outcome.error_message
            else ExtractionRunStatus.PARTIAL if outcome.jobs_failed
            else ExtractionRunStatus.SUCCESS
        )
        run.error_message = outcome.error_message
        source.consecutive_failure_count = 0 if run.status != ExtractionRunStatus.FAILED else source.consecutive_failure_count + 1
        source.last_run_at = started_at
        run.finished_at = datetime.now(timezone.utc).isoformat()
        db.commit()

        if run.status == ExtractionRunStatus.FAILED or source.consecutive_failure_count >= 3:
            notify_admins_of_failure(
                subject=f"Job extraction failing for source #{source.id} ({source.label})",
                body=f"URL: {source.url}\nError: {run.error_message}\nConsecutive failures: {source.consecutive_failure_count}",
            )
        return {"run_id": run.id, "status": run.status.value, "new": run.jobs_new, "updated": run.jobs_updated}

    except Exception as exc:  # noqa: BLE001 - persist failure state, then let Celery's autoretry handle re-queue
        run.status = ExtractionRunStatus.FAILED
        run.error_message = str(exc)[:2000]
        run.finished_at = datetime.now(timezone.utc).isoformat()
        source.consecutive_failure_count += 1
        db.commit()
        logger.bind(job_source_id=job_source_id, run_id=run.id).error("extraction_run_failed: {}", exc)
        raise
    finally:
        db.close()
