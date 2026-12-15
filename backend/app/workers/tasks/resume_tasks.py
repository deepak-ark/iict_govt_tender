from app.core.logging import logger
from app.db.session import SessionLocal
from app.models.student import ApprovalStatus, StudentProfile
from app.models.workflow import NotificationType
from app.services.notifications import notify_user
from app.services.resume_extraction import apply_extraction, run_resume_extraction
from app.services.text_extraction import extract_text
from app.services.file_storage import get_storage
from app.workers.celery_app import celery_app


@celery_app.task(
    name="app.workers.tasks.resume_tasks.process_resume_extraction",
    bind=True,
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_backoff_max=300,
    max_retries=2,
    acks_late=True,
)
def process_resume_extraction(self, resume_id: int, student_id: int, storage_path: str, original_filename: str):
    """Runs off the request thread so a slow AI call never blocks the
    upload response — the client polls (or is pushed, via notifications)
    for extraction status instead of waiting on the HTTP request."""
    db = SessionLocal()
    try:
        student = db.get(StudentProfile, student_id)
        if student is None:
            logger.error("resume_task_student_missing: student_id={}", student_id)
            return

        storage = get_storage()
        content = storage.read_bytes(storage_path)
        text = extract_text(content, original_filename)

        extraction = run_resume_extraction(db, student=student, resume_id=resume_id, resume_text=text)

        # Applied in the same transaction that makes the extraction row visible
        # to the status poll, so "ready" always means the profile is already
        # filled. An approved profile is locked — it's left untouched.
        if student.approval_status == ApprovalStatus.APPROVED:
            logger.info("resume_apply_skipped_profile_approved: student_id={}", student_id)
            body = "Your profile is approved and locked, so your resume wasn't applied to it."
        else:
            apply_extraction(db, student, extraction)
            body = "AI filled in your profile from the resume you uploaded. Review it and make any edits you need."
        db.commit()

        notify_user(
            db, user_id=student.user_id, type_=NotificationType.RESUME_EXTRACTION_READY,
            title="Your profile was updated from your resume", body=body,
            related_entity_type="resume_extraction", related_entity_id=extraction.id,
        )
        db.commit()
        return {"extraction_id": extraction.id}
    except Exception as exc:  # noqa: BLE001
        db.rollback()
        logger.bind(resume_id=resume_id, student_id=student_id).error("resume_task_failed: {}", exc)
        raise
    finally:
        db.close()
