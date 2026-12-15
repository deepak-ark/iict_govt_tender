from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Query, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import func, or_
from sqlalchemy.orm import Session, joinedload

from app.api.deps import get_current_user, get_db, require_permission
from app.core.config import settings
from app.core.time import naive_to_ist, today_ist
from app.core.exceptions import ConflictError, NotFoundError, ValidationAppError
from app.core.time import mysql_ahead_of_utc, to_ist
from app.models.academic import Batch, Teacher
from app.models.auth import User
from app.models.program import Program, ProgramDeclarationLine, Skill
from app.models.student import (
    CV_LATEST_EDUCATION_COUNT, CV_LATEST_EXPERIENCE_COUNT, CV_LATEST_PROJECTS_COUNT,
    ApprovalStatus, Certification, GeneratedResume, GeneratedResumeKind, PlacementPreference, ProfessionalProfile,
    ProjectSkill, StudentAward, StudentDeclarationAcceptance, StudentEducation, StudentExperience,
    StudentProfile, StudentProject, StudentSkill, SkillKind,
)
from app.models.system import FileAsset
from app.services.career_roles import available_roles_for, resolve_role_picks, selected_roles_for, target_roles_for
from app.services.file_storage import get_storage
from app.services.passing_years import passing_year_allowed, passing_years_for
from app.services.professional_summary import generate_professional_summary
from app.services.resume_render import auto_generate_and_store_resume_pdf
from app.services.summary_samples import generate_summary_samples
from app.models.workflow import ApprovalRequest, ApprovalStatusValue, EntityType
from app.schemas.common import MessageOut
from app.schemas.resume import GeneratedResumeOut
from app.schemas.student import (
    AwardIn, AwardOut, AwardSaveIn, CertificationIn, CertificationOut, DeclarationAcceptIn, DeclarationAcceptanceOut, EducationIn, EducationOut, CertificationSaveIn, EducationSaveIn, ExperienceSaveIn, ProjectsSaveIn, SoftwareSkillsSaveIn,
    ExperienceIn, ExperienceOut, PlacementPreferenceIn, PlacementPreferenceOut, ProfessionalSummaryGenerationOut, ProjectIn, ProjectOut, SummarySamplesIn, SummarySamplesOut, SummarySampleOut, SummaryTargetsIn,
    SkillEntryIn, SkillEntryOut, StudentDirectoryOut, StudentDirectoryPageOut, StudentFullDetailOut,
    StudentProfileOut, StudentProfileUpdate,
    StudentRequestOut, StudentRequestSummaryOut, SubmissionChecklistItem, SubmissionChecklistOut,
)

router = APIRouter(prefix="/students", tags=["students"])


def get_own_student_profile(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> StudentProfile:
    profile = db.query(StudentProfile).filter(StudentProfile.user_id == current_user.id).one_or_none()
    if profile is None:
        raise NotFoundError("Student profile for current user")
    return profile


MAX_SUBMISSIONS = 2
_PENDING = (ApprovalStatusValue.SUBMITTED, ApprovalStatusValue.UNDER_REVIEW)


def submission_state(db: Session, profile: StudentProfile) -> dict:
    """How many of the allowed faculty-approval submissions a student has used, and whether they are now blocked.

    An attempt is a submission that faculty have decided on, plus the one currently waiting for a decision (extra
    copies of a still-pending submission count once). A student is blocked when both attempts are used, the last
    one has been decided, and the profile is not approved."""
    rows = db.query(ApprovalRequest).filter(
        ApprovalRequest.entity_type == EntityType.STUDENT_PROFILE, ApprovalRequest.entity_id == profile.id,
    ).all()
    decided = sum(1 for r in rows if r.status not in _PENDING)
    pending = any(r.status in _PENDING for r in rows)
    used = decided + (1 if pending else 0)
    blocked = used >= MAX_SUBMISSIONS and not pending and profile.approval_status != ApprovalStatus.APPROVED
    return {"used": used, "left": max(0, MAX_SUBMISSIONS - used), "pending": pending, "blocked": blocked}


BLOCKED_MESSAGE = (
    f"Your profile has been submitted {MAX_SUBMISSIONS} times without approval, so it is now blocked and can no longer "
    "be edited or submitted."
)


def get_editable_student_profile(profile: StudentProfile = Depends(get_own_student_profile), db: Session = Depends(get_db)) -> StudentProfile:
    """Same as get_own_student_profile, but rejects any write once the
    profile has been approved by faculty — an approved profile is the
    record used for placements, so further edits must go through a
    faculty/admin-driven reopen (e.g. a future revision request), not a
    direct student edit."""
    if profile.approval_status == ApprovalStatus.APPROVED:
        raise ValidationAppError("Your profile has been approved and can no longer be edited.")
    if submission_state(db, profile)["blocked"]:
        raise ValidationAppError(BLOCKED_MESSAGE)
    return profile


# ---- Profile (sections 1, 2, 4) ----

@router.get("/me", response_model=StudentProfileOut)
def get_my_profile(profile: StudentProfile = Depends(get_own_student_profile)):
    return profile


@router.patch("/me", response_model=StudentProfileOut)
def update_my_profile(payload: StudentProfileUpdate, profile: StudentProfile = Depends(get_editable_student_profile), db: Session = Depends(get_db)):
    data = payload.model_dump(exclude_unset=True)

    # The Student ID is assigned by an admin (Students screen / bulk upload) — a student can't change their own.
    data.pop("student_code", None)
    # Likewise the programme and batch: the institute enrols the student, so they are read-only here.
    data.pop("program_id", None)
    data.pop("batch_id", None)

    if "program_id" in data and data["program_id"] is not None:
        if db.get(Program, data["program_id"]) is None:
            raise ValidationAppError(f"Program {data['program_id']} does not exist.")

    if "batch_id" in data and data["batch_id"] is not None:
        batch = db.get(Batch, data["batch_id"])
        if batch is None:
            raise ValidationAppError(f"Batch {data['batch_id']} does not exist.")
        effective_program_id = data.get("program_id", profile.program_id)
        if effective_program_id is not None and batch.program_id != effective_program_id:
            raise ValidationAppError(f"Batch '{batch.name}' does not belong to the selected programme.")

    if data.get("year_of_passing") is not None and not passing_year_allowed(profile, data["year_of_passing"]):
        allowed = passing_years_for(profile.program, profile.batch)
        if allowed:
            raise ValidationAppError(
                f"Year of passing must be one of {', '.join(map(str, allowed))} for your batch and programme."
            )
        raise ValidationAppError(f"Year of passing cannot be later than the current year ({today_ist().year}).")

    if "program_id" in data and data["program_id"] != profile.program_id:
        _carry_programme_links(db, profile, data["program_id"])

    for field, value in data.items():
        setattr(profile, field, value)
    db.commit()
    db.refresh(profile)
    return profile


def _picked_targets(profile: StudentProfile, requested: list[str]) -> list[str]:
    """The job targets the student has selected on the page (unknown names ignored). Summaries are written for these only."""
    available = {r.lower(): r for r in available_roles_for(profile)}
    targets: list[str] = []
    for name in requested:
        role = available.get((name or "").strip().lower())
        if role and role not in targets:
            targets.append(role)
    if not targets:
        raise ValidationAppError("Pick at least one job target first - the summary is written for the job targets you select.")
    return targets[:3]


@router.post("/me/professional-summary/generate", response_model=ProfessionalSummaryGenerationOut)
def generate_my_professional_summary(
    payload: SummaryTargetsIn | None = None,
    profile: StudentProfile = Depends(get_editable_student_profile),
    db: Session = Depends(get_db),
):
    """Returns a draft only; the student can edit it and the normal profile save persists it."""
    software_skills = [skill for skill in profile.skills if skill.kind == SkillKind.SOFTWARE]
    try:
        summary = generate_professional_summary(db, profile, _picked_targets(profile, (payload.job_targets if payload else [])))
    except ValueError as exc:
        raise ValidationAppError(str(exc)) from exc
    return ProfessionalSummaryGenerationOut(summary=summary)


@router.post("/me/professional-summary/samples", response_model=SummarySamplesOut)
def professional_summary_samples(
    payload: SummarySamplesIn, profile: StudentProfile = Depends(get_own_student_profile), db: Session = Depends(get_db),
):
    """Two or three sample summaries written around the student's job targets. Read-only: nothing is saved - the student
    picks one, edits it and the normal save persists it."""
    targets = _picked_targets(profile, payload.job_targets)
    samples, ai = generate_summary_samples(db, profile, targets)
    return SummarySamplesOut(samples=[SummarySampleOut(style=s.style, text=s.text) for s in samples], targets=targets, ai=ai)


_ALLOWED_PHOTO_EXTENSIONS = (".jpg", ".jpeg", ".png")
_MAX_PHOTO_MB = 5


@router.post("/me/photo", response_model=StudentProfileOut)
def upload_profile_photo(
    file: UploadFile, profile: StudentProfile = Depends(get_editable_student_profile), db: Session = Depends(get_db),
):
    """The headshot shown at the top left of the generated ATS resume."""
    filename = file.filename or "photo"
    if not filename.lower().endswith(_ALLOWED_PHOTO_EXTENSIONS):
        raise ValidationAppError("Photo must be a JPG or PNG file")

    content = file.file.read()
    max_bytes = _MAX_PHOTO_MB * 1024 * 1024
    if len(content) == 0 or len(content) > max_bytes:
        raise ValidationAppError(f"Photo must be a non-empty file under {_MAX_PHOTO_MB} MB")

    storage = get_storage()
    storage_path, checksum = storage.save_bytes(content, subdir=f"profile-photos/{profile.id}", original_filename=filename)
    asset = FileAsset(
        owner_user_id=profile.user_id, filename=filename, content_type=file.content_type or "image/jpeg",
        size_bytes=len(content), storage_path=storage_path, checksum_sha256=checksum,
    )
    db.add(asset)
    db.flush()
    profile.profile_photo_asset_id = asset.id
    db.commit()
    db.refresh(profile)
    return profile


@router.get("/me/photo")
def download_profile_photo(profile: StudentProfile = Depends(get_own_student_profile), db: Session = Depends(get_db)):
    asset = db.get(FileAsset, profile.profile_photo_asset_id) if profile.profile_photo_asset_id else None
    if asset is None:
        raise NotFoundError("Profile photo")
    path = get_storage().absolute_path(asset.storage_path)
    return FileResponse(path, media_type=asset.content_type, filename=asset.filename)


_PROGRAMME_LINK_FIELDS = ("github_url", "youtube_url", "artstation_url", "behance_url")


def _carry_programme_links(db: Session, profile: StudentProfile, new_program_id: int | None) -> None:
    """Switching programme re-points the profile links the programme supplies.
    A link is only replaced if the student never customised it — blank, or still
    equal to the OLD programme's value — so a personal GitHub they typed in
    themselves survives the switch."""
    old_program = db.get(Program, profile.program_id) if profile.program_id else None
    new_program = db.get(Program, new_program_id) if new_program_id else None
    for attr in _PROGRAMME_LINK_FIELDS:
        current = getattr(profile, attr)
        old_value = getattr(old_program, attr, None) if old_program else None
        if not current or current == old_value:
            setattr(profile, attr, getattr(new_program, attr, None) if new_program else None)


# ---- Section 5: Education (repeatable) ----

@router.get("/me/education", response_model=list[EducationOut])
def list_education(profile: StudentProfile = Depends(get_own_student_profile)):
    return sorted(profile.education, key=lambda e: e.sort_order)


@router.post("/me/education", response_model=EducationOut, status_code=201)
def add_education(payload: EducationIn, profile: StudentProfile = Depends(get_editable_student_profile), db: Session = Depends(get_db)):
    row = StudentEducation(student_id=profile.id, sort_order=len(profile.education), **payload.model_dump())
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


@router.put("/me/education", response_model=list[EducationOut])
def save_education(payload: EducationSaveIn, profile: StudentProfile = Depends(get_editable_student_profile), db: Session = Depends(get_db)):
    """Saves the education cards as the student arranged them: the list order
    is the entry order (first = latest/highest, which is what the CV shows
    first), cards with an id are updated, new ones are created, and saved
    entries missing from the list were removed on screen, so they're deleted."""
    existing = {row.id: row for row in profile.education}
    unknown = [item.id for item in payload.items if item.id is not None and item.id not in existing]
    if unknown:
        raise NotFoundError("Education entry", unknown[0])

    keep: set[int] = set()
    for order, item in enumerate(payload.items):
        data = item.model_dump(exclude={"id"})
        row = existing.get(item.id) if item.id is not None else None
        if row is None:
            row = StudentEducation(student_id=profile.id)
            db.add(row)
        for field, value in data.items():
            setattr(row, field, value)
        row.sort_order = order
        db.flush()
        keep.add(row.id)

    for row_id, row in existing.items():
        if row_id not in keep:
            db.delete(row)
    db.commit()
    db.refresh(profile)
    return sorted(profile.education, key=lambda e: e.sort_order)


@router.delete("/me/education/{education_id}", response_model=MessageOut)
def remove_education(education_id: int, profile: StudentProfile = Depends(get_editable_student_profile), db: Session = Depends(get_db)):
    row = db.get(StudentEducation, education_id)
    if row is None or row.student_id != profile.id:
        raise NotFoundError("Education entry", education_id)
    db.delete(row)
    db.commit()
    return MessageOut(detail="Removed")


# ---- Professional profile (employment status, experience level, summary) ----

@router.put("/me/professional-profile", response_model=dict)
def upsert_professional_profile(payload: dict, profile: StudentProfile = Depends(get_editable_student_profile), db: Session = Depends(get_db)):
    row = profile.professional_profile
    if row is None:
        row = ProfessionalProfile(student_id=profile.id)
        db.add(row)
    for k in ("employment_status", "experience_level", "total_experience_years", "current_organization", "current_designation", "career_summary"):
        if k in payload:
            setattr(row, k, payload[k])
    db.commit()
    return {"ok": True}


# ---- Section 6: Software knowledge + Section 11: Soft skills ----

@router.get("/me/skills", response_model=list[SkillEntryOut])
def list_skills(profile: StudentProfile = Depends(get_own_student_profile)):
    return sorted(profile.skills, key=lambda s: s.id)


@router.post("/me/skills", response_model=SkillEntryOut, status_code=201)
def add_skill(payload: SkillEntryIn, profile: StudentProfile = Depends(get_editable_student_profile), db: Session = Depends(get_db)):
    row = StudentSkill(student_id=profile.id, source="manual", **payload.model_dump())
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


@router.put("/me/skills/software", response_model=list[SkillEntryOut])
def save_software_skills(
    payload: SoftwareSkillsSaveIn, profile: StudentProfile = Depends(get_editable_student_profile), db: Session = Depends(get_db),
):
    return _save_skill_list(SkillKind.SOFTWARE, payload, profile, db)


@router.put("/me/skills/soft", response_model=list[SkillEntryOut])
def save_soft_skills(
    payload: SoftwareSkillsSaveIn, profile: StudentProfile = Depends(get_editable_student_profile), db: Session = Depends(get_db),
):
    return _save_skill_list(SkillKind.PROFESSIONAL_SOFT, payload, profile, db)


def _save_skill_list(kind: SkillKind, payload: SoftwareSkillsSaveIn, profile: StudentProfile, db: Session) -> list[StudentSkill]:
    """Saves one whole skill list (software or soft) as shown on screen: rows
    with an id are updated, new ones created, saved rows of this kind missing
    from the list (removed on screen) deleted. The other kind is untouched. A
    name that still matches its master skill stays linked to it; an edited
    name becomes the student's own wording."""
    existing = {r.id: r for r in profile.skills if r.kind == kind}
    unknown = [i.id for i in payload.items if i.id is not None and i.id not in existing]
    if unknown:
        raise NotFoundError("Skill entry", unknown[0])

    masters = {s.id: s for s in db.query(Skill).filter(Skill.id.in_([i.skill_id for i in payload.items if i.skill_id])).all()}
    keep: set[int] = set()
    seen_names: set[str] = set()
    seen_masters: set[int] = set()
    for item in payload.items:
        name = item.name.strip()
        if not name or name.lower() in seen_names:
            continue  # blank, or the same skill listed twice
        seen_names.add(name.lower())

        row = existing.get(item.id) if item.id is not None else None
        master = masters.get(item.skill_id) if item.skill_id else (row.skill if row else None)
        linked = master is not None and master.name.strip().lower() == name.lower() and master.id not in seen_masters
        if linked:
            seen_masters.add(master.id)
        if row is None:
            row = StudentSkill(student_id=profile.id, kind=kind, source="manual")
            db.add(row)
        row.skill_id = master.id if linked else None
        row.custom_name = None if linked else name
        row.proficiency = item.proficiency
        db.flush()
        keep.add(row.id)

    for row_id, row in existing.items():
        if row_id not in keep:
            db.delete(row)
    db.commit()
    db.refresh(profile)
    return sorted((r for r in profile.skills if r.kind == kind), key=lambda r: r.id)


@router.delete("/me/skills/{skill_entry_id}", response_model=MessageOut)
def remove_skill(skill_entry_id: int, profile: StudentProfile = Depends(get_editable_student_profile), db: Session = Depends(get_db)):
    row = db.get(StudentSkill, skill_entry_id)
    if row is None or row.student_id != profile.id:
        raise NotFoundError("Skill entry", skill_entry_id)
    db.delete(row)
    db.commit()
    return MessageOut(detail="Removed")


# ---- Section 7: Projects (curriculum-fixed picks; only latest 2 shown in the CV) ----

@router.get("/me/projects", response_model=list[ProjectOut])
def list_projects(profile: StudentProfile = Depends(get_own_student_profile)):
    return sorted(profile.projects, key=lambda p: p.sort_order)


@router.post("/me/projects", response_model=ProjectOut, status_code=201)
def add_project(payload: ProjectIn, profile: StudentProfile = Depends(get_editable_student_profile), db: Session = Depends(get_db)):
    if payload.program_project_id is None and not payload.title_override:
        raise ValidationAppError("Pick a curriculum project or provide title_override for a non-listed one")
    data = payload.model_dump(exclude={"skill_ids"})
    row = StudentProject(student_id=profile.id, sort_order=len(profile.projects), **data)
    db.add(row)
    db.flush()
    for skill_id in payload.skill_ids:
        db.add(ProjectSkill(project_id=row.id, skill_id=skill_id))
    db.commit()
    db.refresh(row)
    return row


@router.put("/me/projects", response_model=list[ProjectOut])
def save_projects(payload: ProjectsSaveIn, profile: StudentProfile = Depends(get_editable_student_profile), db: Session = Depends(get_db)):
    """Saves the project cards as arranged on screen: list order is entry order
    (first = latest, shown first on the CV), cards with an id are updated
    (their attached skills are kept), new ones created, and saved projects
    missing from the list deleted."""
    existing = {row.id: row for row in profile.projects}
    unknown = [i.id for i in payload.items if i.id is not None and i.id not in existing]
    if unknown:
        raise NotFoundError("Project", unknown[0])

    keep: set[int] = set()
    for order, item in enumerate(payload.items):
        row = existing.get(item.id) if item.id is not None else None
        if row is None:
            row = StudentProject(student_id=profile.id)
            db.add(row)
        # A title that matches a curriculum project links to it; anything else is the student's own.
        row.program_project_id = item.program_project_id
        row.title_override = None if item.program_project_id else item.title.strip()
        row.project_type = item.project_type
        row.role = item.role
        row.tools = item.tools
        row.description = item.description
        row.project_url = item.project_url
        row.sort_order = order
        db.flush()
        keep.add(row.id)

    for row_id, row in existing.items():
        if row_id not in keep:
            db.delete(row)
    db.commit()
    db.refresh(profile)
    return sorted(profile.projects, key=lambda p: p.sort_order)


@router.delete("/me/projects/{project_id}", response_model=MessageOut)
def remove_project(project_id: int, profile: StudentProfile = Depends(get_editable_student_profile), db: Session = Depends(get_db)):
    row = db.get(StudentProject, project_id)
    if row is None or row.student_id != profile.id:
        raise NotFoundError("Project", project_id)
    db.delete(row)
    db.commit()
    return MessageOut(detail="Removed")


# ---- Section 8: Experience ----

@router.get("/me/experience", response_model=list[ExperienceOut])
def list_experience(profile: StudentProfile = Depends(get_own_student_profile)):
    return sorted(profile.experience, key=lambda e: e.sort_order)


@router.post("/me/experience", response_model=ExperienceOut, status_code=201)
def add_experience(payload: ExperienceIn, profile: StudentProfile = Depends(get_editable_student_profile), db: Session = Depends(get_db)):
    row = StudentExperience(student_id=profile.id, sort_order=len(profile.experience), **payload.model_dump())
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


@router.put("/me/experience", response_model=list[ExperienceOut])
def save_experience(payload: ExperienceSaveIn, profile: StudentProfile = Depends(get_editable_student_profile), db: Session = Depends(get_db)):
    """Saves the experience cards as arranged on screen: list order is entry
    order, cards with an id are updated, new ones created, and saved entries
    missing from the list deleted. "Currently working here" clears the end month."""
    existing = {row.id: row for row in profile.experience}
    unknown = [i.id for i in payload.items if i.id is not None and i.id not in existing]
    if unknown:
        raise NotFoundError("Experience entry", unknown[0])

    for item in payload.items:
        if not item.is_current and item.start_month and item.end_month and item.end_month < item.start_month:
            raise ValidationAppError(f"The end date for {item.organization} is before its start date.")

    keep: set[int] = set()
    for order, item in enumerate(payload.items):
        row = existing.get(item.id) if item.id is not None else None
        if row is None:
            row = StudentExperience(student_id=profile.id)
            db.add(row)
        row.organization = item.organization.strip()
        row.title = item.title.strip()
        row.employment_type = item.employment_type
        row.start_month = item.start_month
        row.is_current = item.is_current
        row.end_month = None if item.is_current else item.end_month
        row.description = item.description
        row.sort_order = order
        db.flush()
        keep.add(row.id)

    for row_id, row in existing.items():
        if row_id not in keep:
            db.delete(row)
    db.commit()
    db.refresh(profile)
    return sorted(profile.experience, key=lambda e: e.sort_order)


def _get_own_experience(experience_id: int, profile: StudentProfile, db: Session) -> StudentExperience:
    row = db.get(StudentExperience, experience_id)
    if row is None or row.student_id != profile.id:
        raise NotFoundError("Experience entry", experience_id)
    return row


@router.post("/me/experience/{experience_id}/proof", response_model=ExperienceOut)
def upload_experience_proof(
    experience_id: int, file: UploadFile,
    profile: StudentProfile = Depends(get_editable_student_profile), db: Session = Depends(get_db),
):
    """Attaches (or replaces) the supporting document for one experience entry."""
    row = _get_own_experience(experience_id, profile, db)

    filename = file.filename or "document"
    if not filename.lower().endswith(_ALLOWED_PROOF_EXTENSIONS):
        raise ValidationAppError("Supporting document must be a PDF, JPG, or PNG file")

    content = file.file.read()
    max_bytes = settings.MAX_PROOF_SIZE_MB * 1024 * 1024
    if len(content) == 0 or len(content) > max_bytes:
        raise ValidationAppError(f"Supporting document must be a non-empty file under {settings.MAX_PROOF_SIZE_MB} MB")

    storage = get_storage()
    storage_path, checksum = storage.save_bytes(content, subdir=f"experience-proofs/{profile.id}", original_filename=filename)
    asset = FileAsset(
        owner_user_id=profile.user_id, filename=filename, content_type=file.content_type or "application/octet-stream",
        size_bytes=len(content), storage_path=storage_path, checksum_sha256=checksum,
    )
    db.add(asset)
    db.flush()

    row.proof_asset_id = asset.id
    db.commit()
    db.refresh(row)
    return row


@router.get("/me/experience/{experience_id}/proof")
def download_experience_proof(
    experience_id: int, profile: StudentProfile = Depends(get_own_student_profile), db: Session = Depends(get_db),
):
    row = _get_own_experience(experience_id, profile, db)
    if row.proof_asset is None:
        raise NotFoundError("Supporting document for this experience")

    storage = get_storage()
    path = storage.absolute_path(row.proof_asset.storage_path)
    return FileResponse(path, media_type=row.proof_asset.content_type, filename=row.proof_asset.filename)


# ---- Section 9: Certifications ----

@router.get("/me/certifications", response_model=list[CertificationOut])
def list_certifications(profile: StudentProfile = Depends(get_own_student_profile)):
    return sorted(profile.certifications, key=lambda c: c.id)


@router.post("/me/certifications", response_model=CertificationOut, status_code=201)
def add_certification(payload: CertificationIn, profile: StudentProfile = Depends(get_editable_student_profile), db: Session = Depends(get_db)):
    row = Certification(student_id=profile.id, **payload.model_dump())
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


@router.put("/me/certifications", response_model=list[CertificationOut])
def save_certifications(payload: CertificationSaveIn, profile: StudentProfile = Depends(get_editable_student_profile), db: Session = Depends(get_db)):
    """Saves the certification cards as arranged on screen: cards with an id are
    updated (their uploaded proof file is kept), new ones created, and saved
    certifications missing from the list deleted."""
    existing = {row.id: row for row in profile.certifications}
    unknown = [i.id for i in payload.items if i.id is not None and i.id not in existing]
    if unknown:
        raise NotFoundError("Certification", unknown[0])

    for item in payload.items:
        if item.issue_date and item.expiry_date and item.expiry_date < item.issue_date:
            raise ValidationAppError(f"The expiry date for {item.name} is before its issue date.")

    keep: set[int] = set()
    for item in payload.items:
        row = existing.get(item.id) if item.id is not None else None
        if row is None:
            row = Certification(student_id=profile.id)
            db.add(row)
        for field, value in item.model_dump(exclude={"id"}).items():
            setattr(row, field, value)
        db.flush()
        keep.add(row.id)

    for row_id, row in existing.items():
        if row_id not in keep:
            db.delete(row)
    db.commit()
    db.refresh(profile)
    return sorted(profile.certifications, key=lambda c: c.id)


_ALLOWED_PROOF_EXTENSIONS = (".pdf", ".jpg", ".jpeg", ".png")


def _get_own_certification(certification_id: int, profile: StudentProfile, db: Session) -> Certification:
    cert = db.get(Certification, certification_id)
    if cert is None or cert.student_id != profile.id:
        raise NotFoundError("Certification", certification_id)
    return cert


@router.post("/me/certifications/{certification_id}/proof", response_model=CertificationOut)
def upload_certification_proof(
    certification_id: int, file: UploadFile,
    profile: StudentProfile = Depends(get_editable_student_profile), db: Session = Depends(get_db),
):
    cert = _get_own_certification(certification_id, profile, db)

    filename = file.filename or "proof"
    if not filename.lower().endswith(_ALLOWED_PROOF_EXTENSIONS):
        raise ValidationAppError("Proof must be a PDF, JPG, or PNG file")

    content = file.file.read()
    max_bytes = settings.MAX_PROOF_SIZE_MB * 1024 * 1024
    if len(content) == 0 or len(content) > max_bytes:
        raise ValidationAppError(f"Proof file must be a non-empty file under {settings.MAX_PROOF_SIZE_MB} MB")

    storage = get_storage()
    storage_path, checksum = storage.save_bytes(content, subdir=f"certification-proofs/{profile.id}", original_filename=filename)
    asset = FileAsset(
        owner_user_id=profile.user_id, filename=filename, content_type=file.content_type or "application/octet-stream",
        size_bytes=len(content), storage_path=storage_path, checksum_sha256=checksum,
    )
    db.add(asset)
    db.flush()

    cert.proof_asset_id = asset.id
    db.commit()
    db.refresh(cert)
    return cert


@router.get("/me/certifications/{certification_id}/proof")
def download_certification_proof(
    certification_id: int, profile: StudentProfile = Depends(get_own_student_profile), db: Session = Depends(get_db),
):
    cert = _get_own_certification(certification_id, profile, db)
    if cert.proof_asset is None:
        raise NotFoundError("Proof file for this certification")

    storage = get_storage()
    path = storage.absolute_path(cert.proof_asset.storage_path)
    return FileResponse(path, media_type=cert.proof_asset.content_type, filename=cert.proof_asset.filename)


# ---- Section 10: Awards ----

@router.get("/me/awards", response_model=list[AwardOut])
def list_awards(profile: StudentProfile = Depends(get_own_student_profile)):
    return sorted(profile.awards, key=lambda a: a.id)


@router.put("/me/awards", response_model=list[AwardOut])
def save_awards(payload: AwardSaveIn, profile: StudentProfile = Depends(get_editable_student_profile), db: Session = Depends(get_db)):
    """Saves the award cards as arranged on screen: cards with an id are updated
    (their uploaded proof file is kept), new ones created, and saved awards
    missing from the list deleted."""
    existing = {row.id: row for row in profile.awards}
    unknown = [i.id for i in payload.items if i.id is not None and i.id not in existing]
    if unknown:
        raise NotFoundError("Award", unknown[0])

    keep: set[int] = set()
    for item in payload.items:
        row = existing.get(item.id) if item.id is not None else None
        if row is None:
            row = StudentAward(student_id=profile.id)
            db.add(row)
        for field, value in item.model_dump(exclude={"id"}).items():
            setattr(row, field, value)
        db.flush()
        keep.add(row.id)

    for row_id, row in existing.items():
        if row_id not in keep:
            db.delete(row)
    db.commit()
    db.refresh(profile)
    return sorted(profile.awards, key=lambda a: a.id)


@router.post("/me/awards", response_model=AwardOut, status_code=201)
def add_award(payload: AwardIn, profile: StudentProfile = Depends(get_editable_student_profile), db: Session = Depends(get_db)):
    row = StudentAward(student_id=profile.id, **payload.model_dump())
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def _get_own_award(award_id: int, profile: StudentProfile, db: Session) -> StudentAward:
    award = db.get(StudentAward, award_id)
    if award is None or award.student_id != profile.id:
        raise NotFoundError("Award", award_id)
    return award


@router.post("/me/awards/{award_id}/proof", response_model=AwardOut)
def upload_award_proof(
    award_id: int, file: UploadFile,
    profile: StudentProfile = Depends(get_editable_student_profile), db: Session = Depends(get_db),
):
    award = _get_own_award(award_id, profile, db)

    filename = file.filename or "proof"
    if not filename.lower().endswith(_ALLOWED_PROOF_EXTENSIONS):
        raise ValidationAppError("Proof must be a PDF, JPG, or PNG file")

    content = file.file.read()
    max_bytes = settings.MAX_PROOF_SIZE_MB * 1024 * 1024
    if len(content) == 0 or len(content) > max_bytes:
        raise ValidationAppError(f"Proof file must be a non-empty file under {settings.MAX_PROOF_SIZE_MB} MB")

    storage = get_storage()
    storage_path, checksum = storage.save_bytes(content, subdir=f"award-proofs/{profile.id}", original_filename=filename)
    asset = FileAsset(
        owner_user_id=profile.user_id, filename=filename, content_type=file.content_type or "application/octet-stream",
        size_bytes=len(content), storage_path=storage_path, checksum_sha256=checksum,
    )
    db.add(asset)
    db.flush()

    award.proof_asset_id = asset.id
    db.commit()
    db.refresh(award)
    return award


@router.get("/me/awards/{award_id}/proof")
def download_award_proof(
    award_id: int, profile: StudentProfile = Depends(get_own_student_profile), db: Session = Depends(get_db),
):
    award = _get_own_award(award_id, profile, db)
    if award.proof_asset is None:
        raise NotFoundError("Proof file for this award")

    storage = get_storage()
    path = storage.absolute_path(award.proof_asset.storage_path)
    return FileResponse(path, media_type=award.proof_asset.content_type, filename=award.proof_asset.filename)


# ---- Section 3: Placement preferences (logistics; target roles are derived, see services/career_roles.py) ----

def _preference_out(row: PlacementPreference, profile: StudentProfile) -> PlacementPreferenceOut:
    out = PlacementPreferenceOut.model_validate(row)
    out.target_job_roles = available_roles_for(profile)
    # Report only picks the programme still lists, packed into priorities 1..n.
    picks = selected_roles_for(profile) + [None] * 3
    out.role_priority_1, out.role_priority_2, out.role_priority_3 = picks[:3]
    return out


@router.get("/me/placement-preference", response_model=PlacementPreferenceOut)
def get_placement_preference(profile: StudentProfile = Depends(get_own_student_profile), db: Session = Depends(get_db)):
    row = profile.placement_preference
    if row is None:
        row = PlacementPreference(student_id=profile.id)
        db.add(row)
        db.commit()
        db.refresh(row)
    return _preference_out(row, profile)


@router.put("/me/placement-preference", response_model=PlacementPreferenceOut)
def set_placement_preference(payload: PlacementPreferenceIn, profile: StudentProfile = Depends(get_editable_student_profile), db: Session = Depends(get_db)):
    row = profile.placement_preference
    if row is None:
        row = PlacementPreference(student_id=profile.id)
        db.add(row)
    try:
        picks = resolve_role_picks(profile, [payload.role_priority_1, payload.role_priority_2, payload.role_priority_3])
    except ValueError as bad:
        raise ValidationAppError(f"'{bad}' isn't one of the career roles listed for your programme.")
    picks += [None] * 3

    data = payload.model_dump()
    data["role_priority_1"], data["role_priority_2"], data["role_priority_3"] = picks[:3]
    for k, v in data.items():
        setattr(row, k, v)
    db.commit()
    db.refresh(row)
    return _preference_out(row, profile)


# ---- Section 12: Declaration ----

@router.get("/me/declarations", response_model=list[DeclarationAcceptanceOut])
def list_declaration_acceptances(profile: StudentProfile = Depends(get_own_student_profile), db: Session = Depends(get_db)):
    rows = db.query(StudentDeclarationAcceptance).filter(
        StudentDeclarationAcceptance.student_id == profile.id,
    ).all()
    return rows


@router.post("/me/declarations/accept", response_model=MessageOut)
def accept_declaration(payload: DeclarationAcceptIn, profile: StudentProfile = Depends(get_editable_student_profile), db: Session = Depends(get_db)):
    line = db.get(ProgramDeclarationLine, payload.declaration_line_id)
    if line is None:
        raise NotFoundError("Declaration line", payload.declaration_line_id)
    row = db.query(StudentDeclarationAcceptance).filter(
        StudentDeclarationAcceptance.student_id == profile.id,
        StudentDeclarationAcceptance.declaration_line_id == payload.declaration_line_id,
    ).one_or_none()
    if row is None:
        row = StudentDeclarationAcceptance(student_id=profile.id, declaration_line_id=payload.declaration_line_id)
        db.add(row)
    row.accepted = payload.accepted
    db.commit()
    return MessageOut(detail="Recorded")


# ---- Pre-submission completeness checklist (confirmed requirement from the client walkthrough) ----

def _count_line(count: int, noun: str, cv_limit: int | None = None) -> tuple[str, bool]:
    """('3 entered - only your latest 2 will appear on the CV', True) style detail + whether it deserves a notice."""
    if cv_limit is not None and count > cv_limit:
        return f"{count} entered \u2014 only your latest {cv_limit} will appear on the CV", True
    return f"{count} {noun} will appear on the CV" if cv_limit is not None else f"{count} added", False


def _build_checklist(profile: StudentProfile, db: Session) -> SubmissionChecklistOut:
    """What the student sees before generating their CV and submitting. Blocking
    items must be satisfied to submit; the rest (optional sections, the faculty
    review still to come) are informational."""

    def generated(kind: GeneratedResumeKind):
        return db.query(GeneratedResume).filter(
            GeneratedResume.student_id == profile.id, GeneratedResume.kind == kind,
        ).order_by(GeneratedResume.id.desc()).first()

    def when(row) -> str:
        return naive_to_ist(row.created_at).strftime("%d %b %Y") if row is not None and row.created_at else ""

    software = [s for s in profile.skills if s.kind == SkillKind.SOFTWARE]
    soft = [s for s in profile.skills if s.kind == SkillKind.PROFESSIONAL_SOFT]
    pdf_row = generated(GeneratedResumeKind.PDF)

    # LinkedIn is always needed (the portfolio link is optional); GitHub / YouTube / ArtStation / Behance only when
    # the student's programme marks them mandatory.
    required_types = {
        link.link_type.value for link in (profile.program.required_links if profile.program else []) if link.is_required
    }
    candidate_links = [("LinkedIn", profile.linkedin_url, True)] + [
        (label, getattr(profile, attr), link_type in required_types)
        for link_type, label, attr in (
            ("github", "GitHub", "github_url"), ("youtube", "YouTube", "youtube_url"),
            ("artstation", "ArtStation", "artstation_url"), ("behance", "Behance", "behance_url"),
        )
    ]
    missing_links = [name for name, value, needed in candidate_links if needed and not (value or "").strip()]
    needed_names = [name for name, _, needed in candidate_links if needed]
    edu_detail, edu_notice = _count_line(len(profile.education), "qualification(s)", CV_LATEST_EDUCATION_COUNT)
    proj_detail, proj_notice = _count_line(len(profile.projects), "project(s)", CV_LATEST_PROJECTS_COUNT)
    exp_detail, exp_notice = _count_line(len(profile.experience), "entry(s)", CV_LATEST_EXPERIENCE_COUNT)
    declarations_ok = _all_declarations_accepted(profile, db)

    items = [
        SubmissionChecklistItem(
            code="personal", label="Personal information",
            satisfied=bool(profile.first_name and profile.last_name and profile.city),
            detail="Name and location on file" if (profile.first_name and profile.last_name and profile.city) else "Add your name and city on the first step",
        ),
        SubmissionChecklistItem(
            code="links", label="LinkedIn link" if len(needed_names) == 1 else "Professional links",
            satisfied=not missing_links,
            detail=f"{', '.join(needed_names)} added" if not missing_links else f"Still needed: {', '.join(missing_links)}",
        ),
        SubmissionChecklistItem(
            code="summary", label="Professional summary", satisfied=bool(profile.professional_summary),
            detail=f"{len(profile.professional_summary)} characters" if profile.professional_summary else "Write a short summary on the Contact & Links step",
        ),
        SubmissionChecklistItem(
            code="education", label="Education history added", satisfied=len(profile.education) > 0, notice=edu_notice,
            detail=edu_detail if profile.education else "Add at least one qualification",
        ),
        SubmissionChecklistItem(
            code="skills", label="Software & skills", satisfied=len(profile.skills) > 0,
            detail=f"{len(software)} software skill(s) with levels" if profile.skills else "Add at least one software skill",
        ),
        SubmissionChecklistItem(
            code="projects", label="Projects added", satisfied=len(profile.projects) > 0, notice=proj_notice,
            detail=proj_detail if profile.projects else "Add at least one project",
        ),
        SubmissionChecklistItem(
            code="experience", label="Internship / work experience", satisfied=len(profile.experience) > 0,
            blocking=False, notice=exp_notice or not profile.experience,
            detail=exp_detail if profile.experience else "None added \u2014 optional, but recruiters like to see it",
        ),
        SubmissionChecklistItem(
            code="certifications", label="Certifications", satisfied=len(profile.certifications) > 0, blocking=False,
            detail=f"{len(profile.certifications)} added" if profile.certifications else "None added \u2014 optional",
        ),
        SubmissionChecklistItem(
            code="awards", label="Awards & achievements", satisfied=len(profile.awards) > 0, blocking=False,
            detail=f"{len(profile.awards)} added" if profile.awards else "None added \u2014 optional",
        ),
        SubmissionChecklistItem(
            code="soft_skills", label="Professional & soft skills", satisfied=len(soft) > 0, blocking=False,
            notice=not soft, detail=f"{len(soft)} added, each with a level" if soft else "Add a few and set a level \u2014 they show as bars on your CV",
        ),
        SubmissionChecklistItem(
            code="declarations", label="Declaration confirmed", satisfied=declarations_ok,
            detail="All statements ticked" if declarations_ok else "Tick every statement on the Student Declaration step",
        ),
        SubmissionChecklistItem(
            code="resume_pdf", label="ATS PDF resume", satisfied=pdf_row is not None,
            detail=f"Generated {when(pdf_row)}".strip() if pdf_row is not None else "Not generated yet \u2014 use Generate ATS Resume",
        ),
        SubmissionChecklistItem(
            code="faculty", label="Faculty recommendation",
            satisfied=profile.approval_status == ApprovalStatus.APPROVED, blocking=False,
            notice=profile.approval_status != ApprovalStatus.APPROVED,
            detail="Approved by faculty" if profile.approval_status == ApprovalStatus.APPROVED
            else "Pending faculty approval \u2014 added to your CV once approved",
        ),
    ]
    return SubmissionChecklistOut(ready_to_submit=all(i.satisfied for i in items if i.blocking), items=items)


def _all_declarations_accepted(profile: StudentProfile, db: Session) -> bool:
    # The Student Declaration is generic: the same statements for every program.
    lines = db.query(ProgramDeclarationLine).filter(ProgramDeclarationLine.program_id.is_(None)).all()
    if not lines:
        return True
    accepted_ids = {a.declaration_line_id for a in profile.declaration_acceptances if a.accepted}
    return all(line.id in accepted_ids for line in lines)


@router.get("/me/checklist", response_model=SubmissionChecklistOut)
def get_checklist(profile: StudentProfile = Depends(get_own_student_profile), db: Session = Depends(get_db)):
    return _build_checklist(profile, db)


@router.post("/me/submit", response_model=StudentProfileOut)
def submit_profile(profile: StudentProfile = Depends(get_editable_student_profile), db: Session = Depends(get_db)):
    state = submission_state(db, profile)
    if state["pending"]:
        raise ValidationAppError("Your profile is already with faculty for review. You can submit again once it has been reviewed.")
    if state["used"] >= MAX_SUBMISSIONS:
        raise ValidationAppError(BLOCKED_MESSAGE)
    checklist = _build_checklist(profile, db)
    if not checklist.ready_to_submit:
        unmet = [f"{i.label} ({i.detail})" if i.detail else i.label for i in checklist.items if i.blocking and not i.satisfied]
        raise ValidationAppError(f"Profile is not ready to submit: {'; '.join(unmet)}")

    now = datetime.now(timezone.utc).isoformat()
    profile.approval_status = ApprovalStatus.SUBMITTED
    profile.submitted_at = now
    db.add(ApprovalRequest(
        entity_type=EntityType.STUDENT_PROFILE, entity_id=profile.id,
        submitted_by=profile.user_id, status=ApprovalStatusValue.SUBMITTED, submitted_at=now,
    ))
    db.commit()
    db.refresh(profile)
    return profile


@router.get("/me/requests", response_model=StudentRequestSummaryOut)
def my_requests(profile: StudentProfile = Depends(get_own_student_profile), db: Session = Depends(get_db)):
    """Request Analytics for the logged-in student: every submission cycle
    (Submitted -> Pending Review -> Approved/Rejected/Changes Requested ->
    resubmitted) is its own ApprovalRequest row, most recent first."""
    rows = db.query(ApprovalRequest).filter(
        ApprovalRequest.entity_type == EntityType.STUDENT_PROFILE, ApprovalRequest.entity_id == profile.id,
    ).order_by(ApprovalRequest.id.desc()).all()

    pending_statuses = {ApprovalStatusValue.SUBMITTED, ApprovalStatusValue.UNDER_REVIEW}
    state = submission_state(db, profile)
    return StudentRequestSummaryOut(
        max_submissions=MAX_SUBMISSIONS, submissions_used=state["used"], submissions_left=state["left"], blocked=state["blocked"],
        total_requests=len(rows),
        pending_requests=sum(1 for r in rows if r.status in pending_statuses),
        approved_requests=sum(1 for r in rows if r.status == ApprovalStatusValue.APPROVED),
        rejected_requests=sum(1 for r in rows if r.status == ApprovalStatusValue.REJECTED),
        requests=[
            StudentRequestOut(
                id=r.id, status=r.status.value, submitted_at=r.submitted_at,
                reviewed_at=r.reviewed_at, comments=r.comments,
            )
            for r in rows
        ],
    )


# ---- Teacher-scoped review list ----

@router.get("", response_model=list[StudentProfileOut], dependencies=[Depends(require_permission("student.view"))])
def list_students(
    batch_id: int | None = None, program_id: int | None = None,
    current_user: User = Depends(get_current_user), db: Session = Depends(get_db),
):
    query = db.query(StudentProfile)
    if "teacher" in current_user.role_codes() and not (set(current_user.role_codes()) & {"admin", "tpa", "super_admin"}):
        # Non-negotiable #3: teacher access is scoped to assigned program + batch
        # (requirement #7: a teacher only sees the batches they're currently
        # the assigned teacher of — Batch.current_teacher_id, not a stale
        # historical assignment).
        teacher = db.query(Teacher).filter(Teacher.user_id == current_user.id).one_or_none()
        assigned_batch_ids = [b.id for b in (teacher.assigned_batches if teacher else [])]
        query = query.filter(StudentProfile.batch_id.in_(assigned_batch_ids or [-1]))
    if batch_id:
        query = query.filter(StudentProfile.batch_id == batch_id)
    if program_id:
        query = query.filter(StudentProfile.program_id == program_id)
    rows = query.add_columns(User.email).join(User, User.id == StudentProfile.user_id).order_by(
        StudentProfile.first_name, StudentProfile.last_name,
    ).all()
    for profile, email in rows:
        profile.email = email  # not a column: carried to the response so lists can show the login email
    return [profile for profile, _ in rows]


def _reviewer_generated_out(row: GeneratedResume, db: Session) -> GeneratedResumeOut:
    """Same shape as resumes.py's own _out(), but the download_url points at
    the reviewer-scoped route (/resumes/students/{student}/generated/{id}) —
    a faculty/admin/TPA viewer isn't the resume's owner, so they can't use
    the student's own /resumes/generated/{id}/download."""
    return GeneratedResumeOut(
        id=row.id, kind=row.kind, template_code=row.template_code,
        created_at=to_ist(row.created_at, mysql_ahead_of_utc=mysql_ahead_of_utc(db)),
        download_url=f"/resumes/students/{row.student_id}/generated/{row.id}/download",
        public_url=f"/media/{row.file_asset.storage_path}" if row.kind == GeneratedResumeKind.WEBSITE else None,
        preview_url=f"/resumes/students/{row.student_id}/generated/{row.id}/preview" if row.preview_asset_id else None,
    )


def _assert_student_visible_to(current_user: User, profile: StudentProfile, db: Session) -> None:
    """Same scoping rule as list_students, applied to a single-student
    lookup so a teacher can't view a submission outside their own batches
    just by guessing an id."""
    if "teacher" in current_user.role_codes() and not (set(current_user.role_codes()) & {"admin", "tpa", "super_admin"}):
        teacher = db.query(Teacher).filter(Teacher.user_id == current_user.id).one_or_none()
        assigned_batch_ids = {b.id for b in (teacher.assigned_batches if teacher else [])}
        if profile.batch_id not in assigned_batch_ids:
            raise NotFoundError("Student", profile.id)


@router.get("/{student_id}/full", response_model=StudentFullDetailOut, dependencies=[Depends(require_permission("student.view"))])
def get_student_full_detail(student_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Everything a reviewer needs to evaluate one submission — the
    counterpart to /students/me for a teacher/admin looking at someone
    else's profile."""
    profile = db.get(StudentProfile, student_id)
    if profile is None:
        raise NotFoundError("Student", student_id)
    _assert_student_visible_to(current_user, profile, db)

    generated_rows = (
        db.query(GeneratedResume)
        .filter(GeneratedResume.student_id == profile.id)
        .order_by(GeneratedResume.id.desc())
        .all()
    )

    return StudentFullDetailOut(
        profile=StudentProfileOut.model_validate(profile),
        education=[EducationOut.model_validate(e) for e in profile.education],
        skills=[SkillEntryOut.model_validate(s) for s in profile.skills],
        projects=[ProjectOut.model_validate(p) for p in profile.projects],
        experience=[ExperienceOut.model_validate(x) for x in profile.experience],
        certifications=[CertificationOut.model_validate(c) for c in profile.certifications],
        awards=[AwardOut.model_validate(a) for a in profile.awards],
        generated_resumes=[_reviewer_generated_out(r, db) for r in generated_rows],
    )


# ---- Placement-facing directory ("Approved Student Resumes & Portfolios") ----

_DIRECTORY_STATUSES = (ApprovalStatus.SUBMITTED, ApprovalStatus.UNDER_REVIEW, ApprovalStatus.APPROVED)


def _directory_search_filter(q: str | None):
    term = (q or "").strip()
    if not term:
        return None
    needle = f"%{term}%"
    full_name = func.concat(StudentProfile.first_name, " ", StudentProfile.last_name)
    return or_(
        StudentProfile.first_name.ilike(needle),
        StudentProfile.last_name.ilike(needle),
        full_name.ilike(needle),
        StudentProfile.professional_email.ilike(needle),
        StudentProfile.phone.ilike(needle),
    )


def _directory_row(profile: StudentProfile, latest_pdf: GeneratedResume | None, latest_website: GeneratedResume | None, db: Session) -> StudentDirectoryOut:
    if not latest_pdf and profile.approval_status == ApprovalStatus.APPROVED:
        try:
            auto_generate_and_store_resume_pdf(db, profile)
            db.commit()
            latest_pdf = (
                db.query(GeneratedResume)
                .options(joinedload(GeneratedResume.file_asset))
                .filter(GeneratedResume.student_id == profile.id, GeneratedResume.kind == GeneratedResumeKind.PDF)
                .order_by(GeneratedResume.id.desc())
                .first()
            )
        except Exception:
            pass

    pref = profile.placement_preference
    target_job_roles = target_roles_for(profile)
    return StudentDirectoryOut(
        id=profile.id, student_code=profile.student_code,
        first_name=profile.first_name, last_name=profile.last_name, gender=profile.gender,
        email=profile.professional_email, phone=profile.phone,
        program_name=profile.program.name if profile.program else None,
        batch_name=profile.batch.name if profile.batch else None,
        city=profile.city, state=profile.state, country=profile.country,
        linkedin_url=profile.linkedin_url, linkedin_verified=bool(profile.linkedin_verified_at),
        portfolio_url=profile.portfolio_url, github_url=profile.github_url, youtube_url=profile.youtube_url,
        artstation_url=profile.artstation_url, behance_url=profile.behance_url,
        professional_summary=profile.professional_summary,
        target_job_roles=target_job_roles,
        preferred_locations=pref.preferred_locations if pref else None,
        work_mode=pref.work_mode if pref else None,
        employment_type=pref.employment_type if pref else None,
        expected_salary=pref.expected_salary if pref else None,
        willing_to_relocate=bool(pref.willing_to_relocate) if pref else False,
        notice_period=pref.notice_period if pref else None,
        open_to_internship=bool(pref.open_to_internship) if pref else True,
        open_to_full_time=bool(pref.open_to_full_time) if pref else True,
        approval_status=profile.approval_status,
        submitted_at=profile.submitted_at,
        resume_status="Completed" if latest_pdf else "Pending",
        resume_pdf=_reviewer_generated_out(latest_pdf, db) if latest_pdf else None,
        resume_website=_reviewer_generated_out(latest_website, db) if latest_website else None,
    )


def _latest_resumes_by_student(db: Session, student_ids: list[int]) -> tuple[dict[int, GeneratedResume], dict[int, GeneratedResume]]:
    latest_pdf: dict[int, GeneratedResume] = {}
    latest_website: dict[int, GeneratedResume] = {}
    if not student_ids:
        return latest_pdf, latest_website
    resume_rows = (
        db.query(GeneratedResume)
        .options(joinedload(GeneratedResume.file_asset))
        .filter(GeneratedResume.student_id.in_(student_ids))
        .order_by(GeneratedResume.id.desc())
        .all()
    )
    for row in resume_rows:
        if row.kind == GeneratedResumeKind.PDF and row.student_id not in latest_pdf:
            latest_pdf[row.student_id] = row
        elif row.kind == GeneratedResumeKind.WEBSITE and row.student_id not in latest_website:
            latest_website[row.student_id] = row
    return latest_pdf, latest_website


@router.get("/directory", response_model=StudentDirectoryPageOut, dependencies=[Depends(require_permission("student.view"))])
def get_student_directory(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    q: str | None = Query(None, description="Search by student name, email, or phone"),
    include_all: bool = Query(False, alias="all", description="Return every matching row (CSV export)"),
    db: Session = Depends(get_db),
):
    """Submitted-or-further students, pre-joined with program/batch names,
    target job roles, and latest generated PDF/website. Drafts are excluded.
    Pagination and name/email/phone search are applied in SQL so the
    placement directory does not load the full roster on every visit."""
    status_q = db.query(StudentProfile).filter(StudentProfile.approval_status.in_(_DIRECTORY_STATUSES))
    approved_count = status_q.filter(StudentProfile.approval_status == ApprovalStatus.APPROVED).count()
    pending_count = status_q.filter(
        StudentProfile.approval_status.in_((ApprovalStatus.SUBMITTED, ApprovalStatus.UNDER_REVIEW)),
    ).count()

    filtered = status_q
    search = _directory_search_filter(q)
    if search is not None:
        filtered = filtered.filter(search)

    total = filtered.count()
    listing = (
        filtered
        .options(
            joinedload(StudentProfile.program),
            joinedload(StudentProfile.batch),
            joinedload(StudentProfile.placement_preference),
        )
        .order_by(StudentProfile.id.desc())
    )
    if not include_all:
        listing = listing.offset((page - 1) * page_size).limit(page_size)
    profiles = listing.all()

    latest_pdf, latest_website = _latest_resumes_by_student(db, [p.id for p in profiles])
    items = [
        _directory_row(profile, latest_pdf.get(profile.id), latest_website.get(profile.id), db)
        for profile in profiles
    ]
    return StudentDirectoryPageOut(
        items=items,
        total=total,
        page=page,
        page_size=total if include_all else page_size,
        approved_count=approved_count,
        pending_count=pending_count,
    )
