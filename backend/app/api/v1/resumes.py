from fastapi import APIRouter, Depends, UploadFile
from fastapi.responses import FileResponse, HTMLResponse

from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db, require_permission
from app.api.v1.students import _assert_student_visible_to, get_editable_student_profile, get_own_student_profile
from app.models.auth import User
from app.core.config import settings
from app.core.exceptions import NotFoundError, ValidationAppError
from app.core.time import mysql_ahead_of_utc, to_ist
from app.models.ai import ResumeExtraction
from app.models.student import GeneratedResume, GeneratedResumeKind, Resume, StudentProfile
from app.models.system import FileAsset
from app.schemas.resume import (
    GenerateResumeRequest, GeneratedResumeOut, ResumeOut, ResumeTemplateOut, ResumeUploadResponse,
)
from app.services.file_storage import get_storage
from app.services.resume_render import (
    RESUME_TEMPLATES, render_pdf_with_preview, render_portfolio_html, render_sample_html,
)

router = APIRouter(prefix="/resumes", tags=["resumes"])

ALLOWED_EXTENSIONS = (".pdf", ".docx")


@router.post("/upload", response_model=ResumeUploadResponse, status_code=201)
def upload_resume(
    file: UploadFile, profile: StudentProfile = Depends(get_editable_student_profile), db: Session = Depends(get_db),
):
    """The extraction that follows is applied to the profile automatically, so
    an approved (locked) profile can't take part."""
    filename = file.filename or "resume"
    if not filename.lower().endswith(ALLOWED_EXTENSIONS):
        raise ValidationAppError("Only PDF and DOCX resumes are supported (.doc must be re-saved as .docx)")

    content = file.file.read()
    max_bytes = settings.MAX_RESUME_SIZE_MB * 1024 * 1024
    if len(content) == 0 or len(content) > max_bytes:
        raise ValidationAppError(f"Resume must be a non-empty file under {settings.MAX_RESUME_SIZE_MB} MB")

    storage = get_storage()
    storage_path, checksum = storage.save_bytes(content, subdir=f"resumes/{profile.id}", original_filename=filename)

    asset = FileAsset(
        owner_user_id=profile.user_id, filename=filename, content_type=file.content_type or "application/octet-stream",
        size_bytes=len(content), storage_path=storage_path, checksum_sha256=checksum,
    )
    db.add(asset)
    db.flush()

    resume = Resume(student_id=profile.id, file_asset_id=asset.id, original_filename=filename)
    db.add(resume)
    db.commit()
    db.refresh(resume)

    # Async — never blocks the upload response on an AI call (non-negotiable #8).
    from app.workers.tasks.resume_tasks import process_resume_extraction
    task = process_resume_extraction.delay(resume.id, profile.id, storage_path, filename)

    return ResumeUploadResponse(resume_id=resume.id, extraction_status="queued", celery_task_id=task.id)


@router.get("", response_model=list[ResumeOut])
def list_resumes(profile: StudentProfile = Depends(get_own_student_profile)):
    return profile.resumes


@router.get("/{resume_id}/extraction-status", response_model=dict)
def get_extraction_status(resume_id: int, profile: StudentProfile = Depends(get_own_student_profile), db: Session = Depends(get_db)):
    """Polled by the upload UI while the Celery worker processes the resume
    (extraction never runs inline on the upload request — see
    app/workers/tasks/resume_tasks.py). Returns {status: "pending"} until an
    extraction row exists, then {status: "ready", extraction_id: ...}."""
    resume = db.get(Resume, resume_id)
    if resume is None or resume.student_id != profile.id:
        raise NotFoundError("Resume", resume_id)

    extraction = db.query(ResumeExtraction).filter(ResumeExtraction.resume_id == resume_id).order_by(ResumeExtraction.id.desc()).first()
    if extraction is None:
        return {"status": "pending"}
    return {"status": "ready", "extraction_id": extraction.id, "review_status": extraction.status.value}


# ---- Generated resume (ATS PDF + one-page website) ----

def _require_profile_ready_for_resume(profile: StudentProfile) -> None:
    """Resume generation happens BEFORE submission now (submitting requires
    a generated resume on the checklist — see students.py's _build_checklist),
    so this only guards against generating from a still-empty profile, not
    against the student's approval status."""
    if not (profile.first_name and profile.last_name):
        raise ValidationAppError(
            "Fill in your Personal Information (first & last name) before generating a resume."
        )


def _out(row: GeneratedResume, db: Session) -> GeneratedResumeOut:
    return GeneratedResumeOut(
        id=row.id, kind=row.kind, template_code=row.template_code,
        created_at=to_ist(row.created_at, mysql_ahead_of_utc=mysql_ahead_of_utc(db)),
        download_url=f"/resumes/generated/{row.id}/download",
        public_url=f"/media/{row.file_asset.storage_path}" if row.kind == GeneratedResumeKind.WEBSITE else None,
        preview_url=f"/resumes/generated/{row.id}/preview" if row.preview_asset_id else None,
    )


@router.get("/templates", response_model=list[ResumeTemplateOut])
def list_resume_templates():
    return RESUME_TEMPLATES


@router.get("/templates/{template_code}/sample", response_class=HTMLResponse)
def get_template_sample(template_code: str, view: str = "page"):
    """Public and unauthenticated on purpose — this is a fixed, fictional
    profile (never real student data), embedded read-only in the template
    picker so a student can see what a template actually produces before
    generating their own."""
    # view=paper: just the A4 paper page (what the PDF looks like), for the template chooser's thumbnails.
    return HTMLResponse(render_sample_html(template_code, paper=view == "paper"))


@router.get("/generated", response_model=list[GeneratedResumeOut])
def list_generated_resumes(profile: StudentProfile = Depends(get_own_student_profile), db: Session = Depends(get_db)):
    rows = db.query(GeneratedResume).filter(GeneratedResume.student_id == profile.id).order_by(GeneratedResume.id.desc()).all()
    return [_out(r, db) for r in rows]


@router.post("/generate/pdf", response_model=GeneratedResumeOut, status_code=201)
def generate_pdf_resume(
    payload: GenerateResumeRequest, profile: StudentProfile = Depends(get_editable_student_profile), db: Session = Depends(get_db),
):
    _require_profile_ready_for_resume(profile)

    # Remove previous PDF records and files if regenerating
    old_pdfs = db.query(GeneratedResume).filter(
        GeneratedResume.student_id == profile.id, GeneratedResume.kind == GeneratedResumeKind.PDF,
    ).all()
    storage = get_storage()
    for old_row in old_pdfs:
        if old_row.file_asset:
            try:
                storage.absolute_path(old_row.file_asset.storage_path).unlink(missing_ok=True)
            except Exception:
                pass
        if old_row.preview_asset:
            try:
                storage.absolute_path(old_row.preview_asset.storage_path).unlink(missing_ok=True)
            except Exception:
                pass
        db.delete(old_row)
    db.flush()

    pdf_bytes, preview_html = render_pdf_with_preview(payload.template_code, profile)

    storage = get_storage()
    filename = f"{profile.student_code}-resume.pdf"
    storage_path, checksum = storage.save_bytes(pdf_bytes, subdir=f"generated-resumes/{profile.id}", original_filename=filename)
    asset = FileAsset(
        owner_user_id=profile.user_id, filename=filename, content_type="application/pdf",
        size_bytes=len(pdf_bytes), storage_path=storage_path, checksum_sha256=checksum,
    )
    db.add(asset)

    preview_bytes = preview_html.encode("utf-8")
    preview_path, preview_checksum = storage.save_bytes(
        preview_bytes, subdir=f"generated-resumes/{profile.id}", original_filename=f"{profile.student_code}-resume-preview.html",
    )
    preview_asset = FileAsset(
        owner_user_id=profile.user_id, filename=f"{profile.student_code}-resume-preview.html", content_type="text/html",
        size_bytes=len(preview_bytes), storage_path=preview_path, checksum_sha256=preview_checksum,
    )
    db.add(preview_asset)
    db.flush()

    row = GeneratedResume(
        student_id=profile.id, kind=GeneratedResumeKind.PDF,
        template_code=payload.template_code, file_asset_id=asset.id, preview_asset_id=preview_asset.id,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return _out(row, db)


def _remove_previous_websites(db: Session, profile: StudentProfile) -> set[str]:
    """Deletes this student's earlier website records, their stored files and assets. Returns their public URLs."""
    storage = get_storage()
    urls: set[str] = set()
    old_rows = db.query(GeneratedResume).filter(
        GeneratedResume.student_id == profile.id, GeneratedResume.kind == GeneratedResumeKind.WEBSITE,
    ).all()
    for row in old_rows:
        asset = row.file_asset
        if asset is not None:
            urls.add(f"{settings.API_PUBLIC_BASE_URL}/media/{asset.storage_path}")
            try:
                path = storage.absolute_path(asset.storage_path)
                if path.exists():
                    path.unlink()
            except OSError:
                pass  # an already-missing or locked file must not stop the new site being generated
        db.delete(row)
        db.flush()
        if asset is not None:
            db.delete(asset)
    db.flush()
    return urls


@router.post("/generate/website", response_model=GeneratedResumeOut, status_code=201)
def generate_website_resume(
    payload: GenerateResumeRequest, profile: StudentProfile = Depends(get_editable_student_profile), db: Session = Depends(get_db),
):
    _require_profile_ready_for_resume(profile)

    # A modern portfolio page (not the resume layout) — template_code only picks its colours.
    html_bytes = render_portfolio_html(payload.template_code, profile).encode("utf-8")

    # One portfolio per student: the earlier site (its record, file and public address) is removed, so only the
    # newest version is ever listed or reachable.
    previous_urls = _remove_previous_websites(db, profile)

    storage = get_storage()
    filename = f"{profile.student_code}-portfolio.html"
    # Saved under the same local-disk root the app mounts at /media, so the
    # returned public_url is reachable with no dedicated serving endpoint —
    # the whole point of a "website" deliverable is a link a student can share.
    storage_path, checksum = storage.save_bytes(html_bytes, subdir=f"resume-sites/{profile.id}", original_filename=filename)
    asset = FileAsset(
        owner_user_id=profile.user_id, filename=filename, content_type="text/html",
        size_bytes=len(html_bytes), storage_path=storage_path, checksum_sha256=checksum,
    )
    db.add(asset)
    db.flush()

    row = GeneratedResume(
        student_id=profile.id, kind=GeneratedResumeKind.WEBSITE,
        template_code=payload.template_code, file_asset_id=asset.id,
    )
    db.add(row)

    # The Contact & Links step's "Don't have one? Generate a 1-page site"
    # hint promises exactly this — auto-fill Portfolio Website with the
    # freshly generated site. Never overwrite a URL the student already
    # supplied themselves.
    new_url = f"{settings.API_PUBLIC_BASE_URL}/media/{storage_path}"
    # Empty, or still pointing at the site we just replaced -> show the new one. A link the student typed
    # themselves (their own domain, GitHub Pages...) is never overwritten.
    if not profile.portfolio_url or profile.portfolio_url in previous_urls or "/media/resume-sites/" in (profile.portfolio_url or ""):
        profile.portfolio_url = new_url

    db.commit()
    db.refresh(row)
    return _out(row, db)


@router.get("/generated/{generated_id}/download")
def download_generated_resume(
    generated_id: int, profile: StudentProfile = Depends(get_own_student_profile), db: Session = Depends(get_db),
):
    """Forces a real browser download (not a same-tab navigation) via
    FileResponse's default Content-Disposition: attachment — used for the
    PDF preview/download AND for the website's "Download HTML" action,
    since the public /media link alone can't force a download cross-origin."""
    row = db.get(GeneratedResume, generated_id)
    if row is None or row.student_id != profile.id:
        raise NotFoundError("Generated resume", generated_id)

    storage = get_storage()
    path = storage.absolute_path(row.file_asset.storage_path)
    media_type = "application/pdf" if row.kind == GeneratedResumeKind.PDF else "text/html"
    return FileResponse(path, media_type=media_type, filename=row.file_asset.filename)


@router.get("/generated/{generated_id}/preview", response_class=HTMLResponse)
def preview_generated_resume(
    generated_id: int, profile: StudentProfile = Depends(get_own_student_profile), db: Session = Depends(get_db),
):
    """The HTML twin of a generated PDF — the exact content and template that went
    into it, drawn as a paper page for the review popup. Older PDFs generated before
    this existed have none (404), and the popup falls back to showing the PDF."""
    row = db.get(GeneratedResume, generated_id)
    if row is None or row.student_id != profile.id:
        raise NotFoundError("Generated resume", generated_id)
    if row.preview_asset is None:
        raise NotFoundError("Preview for this resume")
    return HTMLResponse(get_storage().read_bytes(row.preview_asset.storage_path).decode("utf-8"))


@router.get(
    "/students/{student_id}/generated/{generated_id}/download",
    dependencies=[Depends(require_permission("student.view"))],
)
def download_student_generated_resume(
    student_id: int, generated_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db),
):
    """Faculty/admin counterpart of download_generated_resume above — lets a
    reviewer open or save a student's generated PDF or website resume from
    the submission review screen, scoped to the same batch-visibility rule
    as the rest of the review endpoints (see students.py's
    _assert_student_visible_to)."""
    profile = db.get(StudentProfile, student_id)
    if profile is None:
        raise NotFoundError("Student", student_id)
    _assert_student_visible_to(current_user, profile, db)

    row = db.get(GeneratedResume, generated_id)
    if row is None or row.student_id != profile.id:
        raise NotFoundError("Generated resume", generated_id)

    storage = get_storage()
    path = storage.absolute_path(row.file_asset.storage_path)
    media_type = "application/pdf" if row.kind == GeneratedResumeKind.PDF else "text/html"
    return FileResponse(path, media_type=media_type, filename=row.file_asset.filename)


@router.get(
    "/students/{student_id}/generated/{generated_id}/preview", response_class=HTMLResponse,
    dependencies=[Depends(require_permission("student.view"))],
)
def preview_student_generated_resume(
    student_id: int, generated_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db),
):
    """Reviewer counterpart of preview_generated_resume: the on-screen HTML twin of a student's
    generated ATS PDF, under the same batch-visibility rule as the reviewer download."""
    profile = db.get(StudentProfile, student_id)
    if profile is None:
        raise NotFoundError("Student", student_id)
    _assert_student_visible_to(current_user, profile, db)

    row = db.get(GeneratedResume, generated_id)
    if row is None or row.student_id != profile.id:
        raise NotFoundError("Generated resume", generated_id)
    if row.preview_asset is None:
        raise NotFoundError("Preview for this resume")
    return HTMLResponse(get_storage().read_bytes(row.preview_asset.storage_path).decode("utf-8"))
