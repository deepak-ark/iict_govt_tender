from app.core.logging import logger
from app.db.session import SessionLocal
from app.models.program import Program
from app.services.job_finder import fetch_all_programs, fetch_for_program
from app.workers.celery_app import celery_app


@celery_app.task(name="app.workers.tasks.job_finder_tasks.fetch_all_programs_task")
def fetch_all_programs_task(trigger: str = "scheduled"):
    """The midnight run: every programme's job targets are searched and the openings refreshed."""
    db = SessionLocal()
    try:
        results = fetch_all_programs(db, trigger=trigger)
        logger.info("job_finder_nightly_done: {} programmes", len(results))
        return [{"run_id": r.run_id, "status": r.status, "new": r.new, "updated": r.updated} for r in results]
    finally:
        db.close()


@celery_app.task(name="app.workers.tasks.job_finder_tasks.fetch_program_task")
def fetch_program_task(program_id: int, trigger: str = "manual", force: bool = False):
    """A TPO's "Fetch now" for one programme."""
    db = SessionLocal()
    try:
        program = db.get(Program, program_id)
        if program is None:
            return {"error": "programme not found"}
        r = fetch_for_program(db, program, trigger=trigger, force=force)
        return {"run_id": r.run_id, "status": r.status, "new": r.new, "updated": r.updated}
    finally:
        db.close()
