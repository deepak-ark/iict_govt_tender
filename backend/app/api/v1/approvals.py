from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db, require_permission
from app.core.config import settings
from app.core.exceptions import NotFoundError, ValidationAppError
from app.core.logging import logger
from app.core.time import mysql_ahead_of_utc, now_ist, to_ist
from app.models.academic import Teacher
from app.models.auth import User
from app.models.student import ApprovalStatus, StudentProfile
from app.api.v1.students import submission_state
from app.models.workflow import ApprovalHistory, ApprovalRequest, ApprovalStatusValue, EntityType, NotificationType
from app.services.email_templates import LOGO_CID, logo_bytes, resume_approved_email, resume_rejected_resubmit_email
from app.services.notifications import notify_user, send_email
from app.services.resume_render import auto_generate_and_store_resume_pdf

router = APIRouter(prefix="/approvals", tags=["approvals"])


class ApprovalOut(BaseModel):
    id: int
    entity_type: str
    entity_id: int
    status: str
    submitted_at: str
    reviewed_at: str | None = None
    student_name: str | None = None
    student_code: str | None = None
    program_name: str | None = None
    batch_name: str | None = None
    remarks: str | None = None
    email_sent: bool | None = None
    email_error: str | None = None
    recipient_email: str | None = None


class ApprovalHistoryEntryOut(BaseModel):
    id: int
    from_status: str | None
    to_status: str
    comments: str | None
    actor_id: int
    created_at: str | None = None


class ApprovalDecision(BaseModel):
    decision: str  # "approved" | "changes_requested" | "rejected"
    comments: str | None = None
    send_email: bool = True


class SendResumeEmailOut(BaseModel):
    success: bool
    recipient_email: str | None = None
    message: str
    error: str | None = None


_DECISION_TO_STATUS = {
    "approved": ApprovalStatusValue.APPROVED,
    "changes_requested": ApprovalStatusValue.CHANGES_REQUESTED,
    "rejected": ApprovalStatusValue.REJECTED,
}
_DECISION_TO_PROFILE_STATUS = {
    "approved": ApprovalStatus.APPROVED,
    "changes_requested": ApprovalStatus.CHANGES_REQUESTED,
    "rejected": ApprovalStatus.REJECTED,
}


def _allowed_student_ids_for(current_user: User, db: Session) -> set[int] | None:
    """None means "no batch scoping applies" (admin/tpa/super_admin see
    everything); a set means "only these student ids" (teacher)."""
    if "teacher" in current_user.role_codes() and not (set(current_user.role_codes()) & {"admin", "tpa", "super_admin"}):
        teacher = db.query(Teacher).filter(Teacher.user_id == current_user.id).one_or_none()
        assigned_batch_ids = {b.id for b in (teacher.assigned_batches if teacher else [])}
        return {
            sp.id for sp in db.query(StudentProfile).filter(StudentProfile.batch_id.in_(assigned_batch_ids or [-1]))
        }
    return None


def _out(
    r: ApprovalRequest,
    db: Session,
    email_sent: bool | None = None,
    email_error: str | None = None,
    recipient_email: str | None = None,
) -> ApprovalOut:
    student = db.get(StudentProfile, r.entity_id)
    remarks = r.comments or ("Completed" if r.status == ApprovalStatusValue.APPROVED else None)
    return ApprovalOut(
        id=r.id, entity_type=r.entity_type.value, entity_id=r.entity_id, status=r.status.value,
        submitted_at=r.submitted_at, reviewed_at=r.reviewed_at,
        student_name=f"{student.first_name} {student.last_name}" if student else None,
        student_code=student.student_code if student else None,
        program_name=student.program.name if student and student.program else None,
        batch_name=student.batch.name if student and student.batch else None,
        remarks=remarks,
        email_sent=email_sent,
        email_error=email_error,
        recipient_email=recipient_email,
    )


@router.get("", response_model=list[ApprovalOut], dependencies=[Depends(require_permission("student.approve"))])
def list_pending_approvals(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Scoped like the rest of the Teacher module: a teacher only sees
    submissions from their assigned batches."""
    query = db.query(ApprovalRequest).filter(
        ApprovalRequest.entity_type == EntityType.STUDENT_PROFILE,
        ApprovalRequest.status.in_([ApprovalStatusValue.SUBMITTED, ApprovalStatusValue.UNDER_REVIEW]),
    )
    requests = query.all()

    allowed = _allowed_student_ids_for(current_user, db)
    if allowed is not None:
        requests = [r for r in requests if r.entity_id in allowed]

    return [_out(r, db) for r in requests]


@router.get("/history", response_model=list[ApprovalOut], dependencies=[Depends(require_permission("student.approve"))])
def list_reviewed_approvals(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Previously reviewed submissions — approved, rejected, or sent back for
    changes — most recently reviewed first."""
    query = db.query(ApprovalRequest).filter(
        ApprovalRequest.entity_type == EntityType.STUDENT_PROFILE,
        ApprovalRequest.status.in_([
            ApprovalStatusValue.APPROVED, ApprovalStatusValue.REJECTED, ApprovalStatusValue.CHANGES_REQUESTED,
        ]),
    )
    requests = query.all()

    allowed = _allowed_student_ids_for(current_user, db)
    if allowed is not None:
        requests = [r for r in requests if r.entity_id in allowed]

    requests.sort(key=lambda r: r.reviewed_at or "", reverse=True)
    return [_out(r, db) for r in requests]


@router.get("/{approval_id}", response_model=ApprovalOut, dependencies=[Depends(require_permission("student.approve"))])
def get_approval(approval_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    request = db.get(ApprovalRequest, approval_id)
    if request is None:
        raise NotFoundError("Approval request", approval_id)
    allowed = _allowed_student_ids_for(current_user, db)
    if allowed is not None and request.entity_id not in allowed:
        raise NotFoundError("Approval request", approval_id)
    return _out(request, db)


@router.get("/{approval_id}/history", response_model=list[ApprovalHistoryEntryOut], dependencies=[Depends(require_permission("student.approve"))])
def get_approval_history(approval_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """The full audit trail for one submission: Submitted -> Pending Review
    -> Approved/Rejected/Changes Requested, in order."""
    request = db.get(ApprovalRequest, approval_id)
    if request is None:
        raise NotFoundError("Approval request", approval_id)
    allowed = _allowed_student_ids_for(current_user, db)
    if allowed is not None and request.entity_id not in allowed:
        raise NotFoundError("Approval request", approval_id)

    rows = db.query(ApprovalHistory).filter(
        ApprovalHistory.approval_request_id == approval_id
    ).order_by(ApprovalHistory.id.asc()).all()
    offset = mysql_ahead_of_utc(db)
    return [
        ApprovalHistoryEntryOut(
            id=h.id, from_status=h.from_status, to_status=h.to_status, comments=h.comments,
            actor_id=h.actor_id,
            created_at=to_ist(h.created_at, mysql_ahead_of_utc=offset).isoformat() if h.created_at else None,
        )
        for h in rows
    ]


@router.post("/{approval_id}/decide", response_model=ApprovalOut, dependencies=[Depends(require_permission("student.approve"))])
def decide_approval(approval_id: int, payload: ApprovalDecision, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    request = db.get(ApprovalRequest, approval_id)
    if request is None:
        raise NotFoundError("Approval request", approval_id)
    if payload.decision not in _DECISION_TO_STATUS:
        raise ValidationAppError("decision must be one of 'approved', 'changes_requested', 'rejected'")
    if payload.decision in ("changes_requested", "rejected") and not payload.comments:
        raise ValidationAppError(f"comments are required when the decision is '{payload.decision}'")

    allowed = _allowed_student_ids_for(current_user, db)
    if allowed is not None and request.entity_id not in allowed:
        raise NotFoundError("Approval request", approval_id)

    from_status = request.status.value
    request.status = _DECISION_TO_STATUS[payload.decision]
    request.reviewer_id = current_user.id
    comments = (payload.comments or "").strip() or None
    if payload.decision == "approved" and not comments:
        comments = "Completed"
    request.comments = comments
    request.reviewed_at = datetime.now(timezone.utc).isoformat()

    db.add(ApprovalHistory(
        approval_request_id=request.id, actor_id=current_user.id,
        from_status=from_status, to_status=request.status.value, comments=comments,
    ))

    email_sent: bool | None = None
    email_error: str | None = None
    recipient_email: str | None = None

    if request.entity_type == EntityType.STUDENT_PROFILE:
        student = db.get(StudentProfile, request.entity_id)
        if student is not None:
            user = db.get(User, student.user_id)
            recipient_email = student.professional_email or (user.email if user else None)

            if payload.decision in ("rejected", "changes_requested"):
                state = submission_state(db, student)
                # If they have used all submissions without approval, mark as REJECTED (blocked)
                # Otherwise set to CHANGES_REQUESTED so the student is prompted to resubmit their resume
                if state["blocked"]:
                    student.approval_status = ApprovalStatus.REJECTED
                else:
                    student.approval_status = ApprovalStatus.CHANGES_REQUESTED

                titles = {
                    "changes_requested": "Changes requested on your resume",
                    "rejected": "Resume Review: Resubmission Required",
                }
                notify_user(
                    db, user_id=student.user_id, type_=NotificationType.APPROVAL_DECISION,
                    title=titles.get(payload.decision, "Resume Review: Resubmission Required"),
                    body=payload.comments or "Faculty reviewed your resume. Corrections are required before approval.",
                    related_entity_type="student_profile", related_entity_id=student.id,
                )

                # Send resubmit email to student without attachment (information only)
                if payload.send_email:
                    if not recipient_email:
                        email_sent = False
                        email_error = "Student has no email address on file"
                        logger.warning("resubmit_email_skipped: student {} has no email", student.id)
                    else:
                        try:
                            review_date = now_ist().strftime("%d %b %Y, %I:%M %p")
                            portal_url = settings.FRONTEND_BASE_URL or "http://localhost:4200"
                            html_body, text_body = resume_rejected_resubmit_email(
                                student_name=f"{student.first_name} {student.last_name}".strip(),
                                student_code=student.student_code,
                                program_name=student.program.name if student.program else None,
                                batch_name=student.batch.name if student.batch else None,
                                reviewer_name=current_user.full_name,
                                review_date=review_date,
                                remarks=payload.comments,
                                portal_url=portal_url,
                            )

                            logo_data = logo_bytes()
                            inline_images = {LOGO_CID: logo_data} if logo_data else None
                            subject = f"Resume Revision Required - {student.first_name} {student.last_name} ({student.student_code})"

                            sent = send_email(
                                to=recipient_email,
                                subject=subject,
                                body=text_body,
                                html_body=html_body,
                                inline_images=inline_images,
                                attachments=None,
                            )
                            email_sent = sent
                            if not sent:
                                from app.services import notifications
                                email_error = notifications.last_error or "Email delivery failed"
                                logger.error("resubmit_email_failed: {}", email_error)
                            else:
                                logger.info("resubmit_email_sent: to={} student_id={}", recipient_email, student.id)
                        except Exception as exc:
                            logger.exception("resubmit_email_failed: {}", exc)
                            email_sent = False
                            email_error = str(exc)

            elif payload.decision == "approved":
                student.approval_status = ApprovalStatus.APPROVED
                notify_user(
                    db, user_id=student.user_id, type_=NotificationType.APPROVAL_DECISION,
                    title="Your profile was reviewed",
                    body=payload.comments or "Your submission has been approved.",
                    related_entity_type="student_profile", related_entity_id=student.id,
                )

                # Always auto-generate and store approved resume PDF
                pdf_bytes, resume_filename = None, None
                try:
                    pdf_bytes, resume_filename = auto_generate_and_store_resume_pdf(db, student)
                except Exception as exc:
                    logger.exception("approval_resume_generation_failed: {}", exc)

                # Email it with attachment if requested
                if payload.send_email:
                    if not recipient_email:
                        email_sent = False
                        email_error = "Student has no email address on file"
                        logger.warning("approval_email_skipped: student {} has no email", student.id)
                    elif not pdf_bytes or not resume_filename:
                        email_sent = False
                        email_error = "Could not generate resume PDF attachment"
                        logger.error("approval_email_failed: resume PDF generation failed")
                    else:
                        try:
                            review_date = now_ist().strftime("%d %b %Y, %I:%M %p")
                            portal_url = settings.FRONTEND_BASE_URL or "http://localhost:4200"
                            html_body, text_body = resume_approved_email(
                                student_name=f"{student.first_name} {student.last_name}".strip(),
                                student_code=student.student_code,
                                program_name=student.program.name if student.program else None,
                                batch_name=student.batch.name if student.batch else None,
                                reviewer_name=current_user.full_name,
                                review_date=review_date,
                                remarks=payload.comments,
                                attachment_filename=resume_filename,
                                portal_url=portal_url,
                            )

                            logo_data = logo_bytes()
                            inline_images = {LOGO_CID: logo_data} if logo_data else None
                            attachments = [(resume_filename, pdf_bytes, "application/pdf")]
                            subject = f"Resume Approved - {student.first_name} {student.last_name} ({student.student_code})"

                            sent = send_email(
                                to=recipient_email,
                                subject=subject,
                                body=text_body,
                                html_body=html_body,
                                inline_images=inline_images,
                                attachments=attachments,
                            )
                            email_sent = sent
                            if not sent:
                                from app.services import notifications
                                email_error = notifications.last_error or "Email delivery failed"
                                logger.error("approval_email_failed: {}", email_error)
                            else:
                                logger.info("approval_email_sent: to={} student_id={}", recipient_email, student.id)
                        except Exception as exc:
                            logger.exception("approval_email_generation_failed: {}", exc)
                            email_sent = False
                            email_error = str(exc)

    db.commit()
    return _out(request, db, email_sent=email_sent, email_error=email_error, recipient_email=recipient_email)


@router.post("/{approval_id}/send-resume-email", response_model=SendResumeEmailOut, dependencies=[Depends(require_permission("student.approve"))])
def send_approved_resume_email(
    approval_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    """Manually send or resend the student's resume notification email.
    If approved: auto-generates verified ATS PDF and sends with attachment.
    If rejected/changes requested: sends resubmission notice with faculty feedback and no attachment."""
    request = db.get(ApprovalRequest, approval_id)
    if request is None:
        raise NotFoundError("Approval request", approval_id)
    allowed = _allowed_student_ids_for(current_user, db)
    if allowed is not None and request.entity_id not in allowed:
        raise NotFoundError("Approval request", approval_id)

    if request.entity_type != EntityType.STUDENT_PROFILE:
        raise ValidationAppError("Can only email resumes for student profile approvals.")

    student = db.get(StudentProfile, request.entity_id)
    if student is None:
        raise NotFoundError("Student profile", request.entity_id)

    user = db.get(User, student.user_id)
    recipient_email = student.professional_email or (user.email if user else None)
    if not recipient_email:
        return SendResumeEmailOut(
            success=False,
            recipient_email=None,
            message="Student has no registered or professional email address on file.",
            error="Missing email address",
        )

    try:
        review_date = now_ist().strftime("%d %b %Y, %I:%M %p")
        portal_url = settings.FRONTEND_BASE_URL or "http://localhost:4200"
        logo_data = logo_bytes()
        inline_images = {LOGO_CID: logo_data} if logo_data else None

        if request.status in (ApprovalStatusValue.REJECTED, ApprovalStatusValue.CHANGES_REQUESTED):
            html_body, text_body = resume_rejected_resubmit_email(
                student_name=f"{student.first_name} {student.last_name}".strip(),
                student_code=student.student_code,
                program_name=student.program.name if student.program else None,
                batch_name=student.batch.name if student.batch else None,
                reviewer_name=current_user.full_name,
                review_date=review_date,
                remarks=request.comments,
                portal_url=portal_url,
            )
            subject = f"Resume Revision Required - {student.first_name} {student.last_name} ({student.student_code})"
            attachments = None
            success_msg = f"Resubmit notification email was successfully sent to {recipient_email}."
        else:
            pdf_bytes, resume_filename = auto_generate_and_store_resume_pdf(db, student)
            html_body, text_body = resume_approved_email(
                student_name=f"{student.first_name} {student.last_name}".strip(),
                student_code=student.student_code,
                program_name=student.program.name if student.program else None,
                batch_name=student.batch.name if student.batch else None,
                reviewer_name=current_user.full_name,
                review_date=review_date,
                remarks=request.comments,
                attachment_filename=resume_filename,
                portal_url=portal_url,
            )
            attachments = [(resume_filename, pdf_bytes, "application/pdf")]
            subject = f"Resume Approved - {student.first_name} {student.last_name} ({student.student_code})"
            success_msg = f"Approved resume PDF was successfully emailed to {recipient_email}."

        sent = send_email(
            to=recipient_email,
            subject=subject,
            body=text_body,
            html_body=html_body,
            inline_images=inline_images,
            attachments=attachments,
        )
        db.commit()

        if not sent:
            from app.services import notifications
            err = notifications.last_error or "Mail provider refused the message"
            return SendResumeEmailOut(
                success=False,
                recipient_email=recipient_email,
                message=f"Failed to send resume email: {err}",
                error=err,
            )

        return SendResumeEmailOut(
            success=True,
            recipient_email=recipient_email,
            message=success_msg,
        )
    except Exception as exc:
        logger.exception("send_resume_email failed: {}", exc)
        return SendResumeEmailOut(
            success=False,
            recipient_email=recipient_email,
            message=f"Error sending resume email: {exc}",
            error=str(exc),
        )


