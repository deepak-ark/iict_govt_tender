from celery import Celery

from app.core.config import settings

celery_app = Celery(
    "iict_resume",
    broker=settings.CELERY_BROKER_URL,
    backend=settings.CELERY_RESULT_BACKEND,
    include=["app.workers.tasks.resume_tasks", "app.workers.tasks.job_tasks", "app.workers.tasks.job_finder_tasks"],
)

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone=settings.SCHEDULER_TIMEZONE,
    enable_utc=True,
    task_acks_late=True,              # a crashed worker re-delivers, never silently drops
    worker_prefetch_multiplier=1,     # fair dispatch across resume/job workers
    task_default_retry_delay=30,
    result_expires=60 * 60 * 24 * 7,
    beat_max_loop_interval=30,        # how often beat re-checks the DB-driven schedule
)
