from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.api.v1.students import get_own_student_profile
from app.core.exceptions import NotFoundError
from app.models.placement import ApplicationStatus, Job, PlacementSubmission, PlacementSubmissionStudent, StudentJobApplication
from app.models.student import StudentProfile
from app.schemas.job import (
    ApplicationStatusUpdate, JobApplicationOut, SharedDetailsOut, JobDashboardSummary, JobOut, MatchedJobOut, SuggestionResult,
)
from app.services.career_roles import available_roles_for, selected_roles_for
from app.services.matching import compute_match
from app.services.opportunity_ai import suggest_for_student

router = APIRouter(prefix="/jobs", tags=["jobs"])


def _visible_jobs(db: Session, profile: StudentProfile):
    """Active jobs for the student's own programme. AI-suggested ones are limited to the target roles the
    student is working towards (their prioritised picks, else every role of the programme)."""
    query = db.query(Job).filter(Job.is_active.is_(True))
    if profile.program_id:
        query = query.filter(Job.program_id == profile.program_id)
    roles = selected_roles_for(profile) or available_roles_for(profile)
    return query.filter(or_(Job.suggested_role.is_(None), Job.suggested_role.in_(roles or [""])))


@router.get("/matched", response_model=list[MatchedJobOut])
def matched_jobs(min_score: float = 0.0, profile: StudentProfile = Depends(get_own_student_profile), db: Session = Depends(get_db)):
    """Jobs extracted for the student's own program, ranked by hybrid match
    score. This is what the Opportunities page renders. Never shows jobs
    outside the student's own program — the program filter below is the
    entire "avoid unrelated opportunities" mechanism."""
    jobs = _visible_jobs(db, profile).all()

    applications = {
        a.job_id: a for a in db.query(StudentJobApplication).filter(StudentJobApplication.student_id == profile.id)
    }

    results = []
    for job in jobs:
        breakdown = compute_match(db, student=profile, job=job)
        if breakdown.final_score >= min_score:
            application = applications.get(job.id)
            results.append(
                MatchedJobOut(
                    job=JobOut.model_validate(job), match_score=breakdown.final_score,
                    matched_skills=breakdown.matched_skills or [], missing_skills=breakdown.missing_skills or [],
                    role_priority=breakdown.role_priority,
                    required_skill_score=breakdown.required_skill_score,
                    preferred_skill_score=breakdown.preferred_skill_score,
                    program_career_score=breakdown.program_career_score,
                    application_status=application.status.value if application else None,
                )
            )
    results.sort(key=lambda r: r.match_score, reverse=True)
    return results


@router.post("/suggest", response_model=SuggestionResult)
def suggest_opportunities(force: bool = False, profile: StudentProfile = Depends(get_own_student_profile), db: Session = Depends(get_db)):
    """Asks the AI (DeepSeek) which entry-level opportunities fit the student's course and prioritised target
    roles. Roles suggested within the last week are reused unless force=true."""
    return suggest_for_student(db, profile, force=force)


@router.post("/{job_id}/view", response_model=dict)
def mark_job_viewed(job_id: int, profile: StudentProfile = Depends(get_own_student_profile), db: Session = Depends(get_db)):
    """Called when the student clicks "View Job" (opens the listing on its
    source site). Only ever moves a fresh recommendation to 'viewed' — never
    downgrades an application that has already progressed further."""
    job = db.get(Job, job_id)
    if job is None:
        raise NotFoundError("Job", job_id)

    application = db.query(StudentJobApplication).filter(
        StudentJobApplication.student_id == profile.id, StudentJobApplication.job_id == job_id
    ).one_or_none()
    if application is None:
        application = StudentJobApplication(student_id=profile.id, job_id=job_id, status=ApplicationStatus.VIEWED)
        db.add(application)
    elif application.status == ApplicationStatus.RECOMMENDED:
        application.status = ApplicationStatus.VIEWED
    db.commit()
    return {"ok": True, "status": application.status.value}


@router.get("/applications", response_model=list[JobApplicationOut])
def list_applications(profile: StudentProfile = Depends(get_own_student_profile), db: Session = Depends(get_db)):
    """Application History — every job the student has moved past 'recommended'
    on (viewed, applied, or any later stage), most recently updated first."""
    rows = db.query(StudentJobApplication).filter(
        StudentJobApplication.student_id == profile.id,
        StudentJobApplication.status != ApplicationStatus.RECOMMENDED,
    ).order_by(StudentJobApplication.updated_at.desc()).all()
    # Jobs the Training & Placement team shared this student's resume for: the employer and how it was sent.
    shared: dict[int, SharedDetailsOut] = {}
    entries = (
        db.query(PlacementSubmissionStudent, PlacementSubmission)
        .join(PlacementSubmission, PlacementSubmission.id == PlacementSubmissionStudent.submission_id)
        .filter(PlacementSubmissionStudent.student_id == profile.id)
        .order_by(PlacementSubmission.id)
        .all()
    )
    for entry, sub in entries:  # ordered oldest -> newest, so the latest sharing of a job wins
        shared[sub.job_id] = SharedDetailsOut(
            submission_id=sub.id, channel=sub.channel.value, shared_at=sub.submitted_at, shared_by=sub.submitted_by.full_name,
            job_target=sub.job_target, employer_name=sub.employer_name or sub.job.company_name,
            employer_website=sub.employer_website, employer_domain=sub.employer_domain,
            employer_email=sub.employer_contact_email or sub.employer_email, employer_phone=sub.employer_phone,
            employer_contact_name=sub.employer_contact_name, employer_response=entry.employer_response, responded_at=entry.responded_at,
            email_status=sub.email_status,
        )
    return [
        JobApplicationOut(
            id=a.id, job=JobOut.model_validate(a.job), status=a.status,
            applied_at=a.applied_at, remarks=a.remarks, updated_at=a.updated_at, shared=shared.get(a.job_id),
        )
        for a in rows
    ]


@router.get("/dashboard", response_model=JobDashboardSummary)
def job_dashboard(profile: StudentProfile = Depends(get_own_student_profile), db: Session = Depends(get_db)):
    # "Recommended" counts currently-matched active jobs, not application rows —
    # a job with no StudentJobApplication row yet is still a live recommendation.
    recommended_count = _visible_jobs(db, profile).count()

    applications = db.query(StudentJobApplication).filter(StudentJobApplication.student_id == profile.id).all()
    counts = {status: 0 for status in ApplicationStatus}
    for a in applications:
        counts[a.status] += 1
    return JobDashboardSummary(
        recommended_count=recommended_count,
        viewed_count=counts[ApplicationStatus.VIEWED],
        applied_count=counts[ApplicationStatus.APPLIED],
        in_progress_count=counts[ApplicationStatus.SHORTLISTED] + counts[ApplicationStatus.INTERVIEW],
        selected_count=counts[ApplicationStatus.SELECTED],
        rejected_count=counts[ApplicationStatus.REJECTED],
        total_applications=len(applications),
    )


@router.post("/{job_id}/status", response_model=dict)
def update_application_status(job_id: int, payload: ApplicationStatusUpdate, profile: StudentProfile = Depends(get_own_student_profile), db: Session = Depends(get_db)):
    """Student marks their own external-application progress — the platform
    tracks status, it never submits the application on their behalf
    (non-negotiable #13)."""
    job = db.get(Job, job_id)
    if job is None:
        raise NotFoundError("Job", job_id)

    application = db.query(StudentJobApplication).filter(
        StudentJobApplication.student_id == profile.id, StudentJobApplication.job_id == job_id
    ).one_or_none()
    if application is None:
        application = StudentJobApplication(student_id=profile.id, job_id=job_id)
        db.add(application)

    application.status = payload.status
    application.remarks = payload.remarks
    if payload.status == ApplicationStatus.APPLIED and not application.applied_at:
        application.applied_at = datetime.now(timezone.utc).isoformat()
    db.commit()
    return {"ok": True, "status": application.status.value}
