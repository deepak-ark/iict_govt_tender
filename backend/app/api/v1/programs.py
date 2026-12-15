import re

from fastapi import APIRouter, Depends, UploadFile
from sqlalchemy import func
from sqlalchemy.orm import Session, selectinload

from app.api.deps import get_db, require_permission
from app.core.exceptions import NotFoundError, ValidationAppError
from app.services.declarations import ensure_default_declarations
from app.models.program import (
    Program, ProgramDeclarationLine, ProgramEnrollmentStep, ProgramFeature, ProgramObjective,
    ProgramOpportunityCategory, ProgramOpportunityRole, ProgramProject, ProgramRequiredLink,
    ProgramSkill, ProgramStatus, ProgramUSP, Skill, SkillCategory,
)
from app.models.academic import Batch
from app.models.student import StudentProfile
from app.models.system import FileAsset
from app.schemas.common import MessageOut
from app.schemas.program import (
    DeclarationLineOut, OpportunityCategoryCreate, OpportunityCategoryOut,
    OpportunityRoleCreate, OpportunityRoleOut, PointCreate, PointOut, ProgramCreate, ProgramOut,
    ProgramProjectCreate, ProgramProjectOut, ProgramRequiredLinkSet, ProgramUpdate, SkillCreate, SkillOut,
)
from app.services.file_storage import get_storage

from app.services.programme_links import sync_program_students

router = APIRouter(prefix="/programs", tags=["programs"])
skills_router = APIRouter(prefix="/skills", tags=["skills"])

_PROGRAM_DETAIL_OPTIONS = [
    selectinload(Program.skills).selectinload(ProgramSkill.skill),
    selectinload(Program.required_links),
    selectinload(Program.objectives),
    selectinload(Program.features),
    selectinload(Program.usps),
    selectinload(Program.enrollment_steps),
    selectinload(Program.opportunity_categories).selectinload(ProgramOpportunityCategory.roles),
    selectinload(Program.cover_image),
]

_ALLOWED_IMAGE_EXTENSIONS = (".png", ".jpg", ".jpeg", ".webp")
_MAX_COVER_IMAGE_MB = 5


def _get_program_or_404(db: Session, program_id: int) -> Program:
    program = db.get(Program, program_id)
    if program is None:
        raise NotFoundError("Program", program_id)
    return program


# ---- Skills master (Super Admin) ----

@skills_router.get("", response_model=list[SkillOut])
def list_skills(db: Session = Depends(get_db)):
    return db.query(Skill).filter(Skill.is_active.is_(True)).order_by(Skill.name).all()


@skills_router.post("", response_model=SkillOut, status_code=201, dependencies=[Depends(require_permission("skill.create"))])
def create_skill(payload: SkillCreate, db: Session = Depends(get_db)):
    skill = Skill(**payload.model_dump())
    db.add(skill)
    db.commit()
    db.refresh(skill)
    return skill


# ---- Programs (Super Admin owns master config) ----

def _with_counts(db: Session, programs: list[Program]) -> list[Program]:
    """Attaches `batch_count` and `student_count` (students in any of its batches) to each programme."""
    ids = [p.id for p in programs]
    if not ids:
        return programs
    batches = dict(db.query(Batch.program_id, func.count(Batch.id)).filter(Batch.program_id.in_(ids)).group_by(Batch.program_id).all())
    students = dict(
        db.query(Batch.program_id, func.count(StudentProfile.id))
        .join(StudentProfile, StudentProfile.batch_id == Batch.id)
        .filter(Batch.program_id.in_(ids)).group_by(Batch.program_id).all()
    )
    for program in programs:
        program.batch_count = batches.get(program.id, 0)
        program.student_count = students.get(program.id, 0)
    return programs


@router.get("/declarations", response_model=list[DeclarationLineOut])
def list_generic_declarations(db: Session = Depends(get_db)):
    """The Student Declaration: the same statements for every program."""
    return db.query(ProgramDeclarationLine).filter(
        ProgramDeclarationLine.program_id.is_(None)
    ).order_by(ProgramDeclarationLine.sort_order).all()


@router.get("", response_model=list[ProgramOut])
def list_programs(db: Session = Depends(get_db)):
    """Backs the Program listing page — every row's duration, skill count,
    batch count and student count come straight off this response."""
    return _with_counts(db, db.query(Program).options(*_PROGRAM_DETAIL_OPTIONS).order_by(Program.name).all())


@router.get("/{program_id}", response_model=ProgramOut)
def get_program(program_id: int, db: Session = Depends(get_db)):
    program = db.query(Program).options(*_PROGRAM_DETAIL_OPTIONS).filter(Program.id == program_id).one_or_none()
    if program is None:
        raise NotFoundError("Program", program_id)
    _with_counts(db, [program])
    return program


def _set_soft_skills(db: Session, program: Program, names: list[str]) -> None:
    """Makes the programme's suggested soft skills exactly `names` (in that
    order): links to existing master skills are kept, new names create a
    soft-skill master entry, and links no longer listed are dropped. Other
    skill categories on the programme are untouched."""
    wanted: list[str] = []
    for raw in names:
        name = raw.strip()[:120]
        if name and name.lower() not in {w.lower() for w in wanted}:
            wanted.append(name)

    soft_links = [ps for ps in sorted(program.skills, key=lambda ps: ps.id) if ps.skill.category == SkillCategory.SOFT_SKILL]
    by_name = {ps.skill.name.lower(): ps for ps in soft_links}
    for key, link in by_name.items():
        if key not in {w.lower() for w in wanted}:
            db.delete(link)

    for name in wanted:
        if name.lower() in by_name:
            continue
        skill = db.query(Skill).filter(func.lower(Skill.name) == name.lower(), Skill.category == SkillCategory.SOFT_SKILL).first()
        if skill is None:
            base = f"soft-{re.sub(r'[^a-z0-9]+', '-', name.lower()).strip('-')}"[:110] or "soft-skill"
            code, n = base, 1
            while db.query(Skill.id).filter(Skill.code == code).first() is not None:
                n += 1
                code = f"{base}-{n}"
            skill = Skill(name=name, code=code, category=SkillCategory.SOFT_SKILL)
            db.add(skill)
            db.flush()
        db.add(ProgramSkill(program_id=program.id, skill_id=skill.id))
    db.flush()


def _set_required_links(program: Program, links: list[ProgramRequiredLinkSet]) -> None:
    """Upserts one ProgramRequiredLink row per link type given; link types not in the list keep their rows."""
    existing = {row.link_type: row for row in program.required_links}
    for link in links:
        row = existing.get(link.link_type)
        if row is not None:
            row.is_required = link.is_required
        else:
            program.required_links.append(ProgramRequiredLink(link_type=link.link_type, is_required=link.is_required))


@router.post("", response_model=ProgramOut, status_code=201, dependencies=[Depends(require_permission("program.create"))])
def create_program(payload: ProgramCreate, db: Session = Depends(get_db)):
    if db.query(Program.id).filter(func.lower(func.trim(Program.name)) == payload.name.strip().lower()).first():
        raise ValidationAppError(f"A program with name '{payload.name.strip()}' already exists")
    if db.query(Program.id).filter(func.lower(func.trim(Program.code)) == payload.code.strip().lower()).first():
        raise ValidationAppError(f"A program with code '{payload.code.strip()}' already exists")
    program = Program(
        name=payload.name, code=payload.code, duration_label=payload.duration_label,
        tagline=payload.tagline, short_description=payload.short_description,
        description=payload.description, status=ProgramStatus.DRAFT,
        github_url=payload.github_url, youtube_url=payload.youtube_url,
        artstation_url=payload.artstation_url, behance_url=payload.behance_url,
    )
    db.add(program)
    db.flush()

    for skill_id in payload.skill_ids:
        db.add(ProgramSkill(program_id=program.id, skill_id=skill_id))
    if payload.soft_skills is not None:
        db.flush()
        _set_soft_skills(db, program, payload.soft_skills)
    for link in payload.required_links:
        db.add(ProgramRequiredLink(program_id=program.id, link_type=link.link_type, is_required=link.is_required))

    ensure_default_declarations(db)  # the 3 default Student Declaration statements, if they are not there yet
    db.commit()
    return get_program(program.id, db)


@router.patch("/{program_id}", response_model=ProgramOut, dependencies=[Depends(require_permission("program.update"))])
def update_program(program_id: int, payload: ProgramUpdate, db: Session = Depends(get_db)):
    program = _get_program_or_404(db, program_id)
    changes = payload.model_dump(exclude_unset=True)
    if "name" in changes and changes["name"]:
        name_clean = changes["name"].strip()
        existing = db.query(Program.id).filter(
            func.lower(func.trim(Program.name)) == name_clean.lower(),
            Program.id != program_id,
        ).first()
        if existing:
            raise ValidationAppError(f"A program with name '{name_clean}' already exists")
    soft_skills = changes.pop("soft_skills", None)
    changes.pop("required_links", None)
    for field, value in changes.items():
        setattr(program, field, value)
    if soft_skills is not None:
        _set_soft_skills(db, program, soft_skills)
    if payload.required_links is not None:
        _set_required_links(program, payload.required_links)
    ensure_default_declarations(db)  # same defaults when a program is edited
    sync_program_students(db, program)  # fills blank student links from the program
    db.commit()
    return get_program(program_id, db)


@router.post("/{program_id}/publish", response_model=ProgramOut, dependencies=[Depends(require_permission("program.publish"))])
def publish_program(program_id: int, db: Session = Depends(get_db)):
    program = _get_program_or_404(db, program_id)
    program.status = ProgramStatus.PUBLISHED
    db.commit()
    return get_program(program_id, db)


# ---- Cover image (shown on the listing card and detail page hero) ----

@router.post(
    "/{program_id}/cover-image", response_model=ProgramOut,
    dependencies=[Depends(require_permission("program.update"))],
)
def upload_cover_image(program_id: int, file: UploadFile, db: Session = Depends(get_db)):
    program = _get_program_or_404(db, program_id)

    filename = file.filename or "cover"
    if not filename.lower().endswith(_ALLOWED_IMAGE_EXTENSIONS):
        raise ValidationAppError("Cover image must be a PNG, JPG, or WEBP file")

    content = file.file.read()
    max_bytes = _MAX_COVER_IMAGE_MB * 1024 * 1024
    if len(content) == 0 or len(content) > max_bytes:
        raise ValidationAppError(f"Cover image must be a non-empty file under {_MAX_COVER_IMAGE_MB} MB")

    storage = get_storage()
    storage_path, checksum = storage.save_bytes(content, subdir="program-covers", original_filename=filename)
    asset = FileAsset(
        filename=filename, content_type=file.content_type or "image/*",
        size_bytes=len(content), storage_path=storage_path, checksum_sha256=checksum,
    )
    db.add(asset)
    db.flush()

    program.cover_image_asset_id = asset.id
    db.commit()
    return get_program(program_id, db)


@router.delete(
    "/{program_id}/cover-image", response_model=ProgramOut,
    dependencies=[Depends(require_permission("program.update"))],
)
def remove_cover_image(program_id: int, db: Session = Depends(get_db)):
    program = _get_program_or_404(db, program_id)
    program.cover_image_asset_id = None
    db.commit()
    return get_program(program_id, db)


# ---- Curriculum-fixed project list per program ----

@router.get("/{program_id}/projects", response_model=list[ProgramProjectOut])
def list_program_projects(program_id: int, db: Session = Depends(get_db)):
    return db.query(ProgramProject).filter(
        ProgramProject.program_id == program_id, ProgramProject.is_active.is_(True)
    ).all()


@router.post(
    "/{program_id}/projects", response_model=ProgramProjectOut, status_code=201,
    dependencies=[Depends(require_permission("program.update"))],
)
def add_program_project(program_id: int, payload: ProgramProjectCreate, db: Session = Depends(get_db)):
    project = ProgramProject(program_id=program_id, **payload.model_dump())
    db.add(project)
    db.commit()
    db.refresh(project)
    return project


# ---- Declaration lines (student-facing, editable by Super Admin/TPA) ----

@router.get("/{program_id}/declarations", response_model=list[DeclarationLineOut])
def list_declaration_lines(program_id: int, db: Session = Depends(get_db)):
    # Declarations are generic now; this older per-program path returns the same list for any program.
    return list_generic_declarations(db)


# ---- Program detail-page point sections: each one is a flat bullet list
# with its own dynamic add/remove, matching the "Program Objectives" /
# "Key Course Features" / "Why Choose Us?" / "Enrollment Process" layout. ----

def _make_point_routes(path: str, model, relation_name: str, permission: str = "program.update"):
    """Registers GET/POST/DELETE for one point-list section. All five
    sections (objectives, features, usps, enrollment steps) share the exact
    same shape, so this avoids retyping the same four routes five times —
    the routes themselves are still perfectly ordinary REST endpoints."""

    @router.get(f"/{{program_id}}/{path}", response_model=list[PointOut], name=f"list_{path}")
    def _list(program_id: int, db: Session = Depends(get_db)):
        return db.query(model).filter(model.program_id == program_id).order_by(model.sort_order).all()

    @router.post(
        f"/{{program_id}}/{path}", response_model=PointOut, status_code=201, name=f"add_{path}",
        dependencies=[Depends(require_permission(permission))],
    )
    def _add(program_id: int, payload: PointCreate, db: Session = Depends(get_db)):
        _get_program_or_404(db, program_id)
        count = db.query(model).filter(model.program_id == program_id).count()
        row = model(program_id=program_id, text=payload.text, sort_order=count)
        db.add(row)
        db.commit()
        db.refresh(row)
        return row

    @router.delete(
        f"/{{program_id}}/{path}/{{point_id}}", response_model=MessageOut, name=f"remove_{path}",
        dependencies=[Depends(require_permission(permission))],
    )
    def _remove(program_id: int, point_id: int, db: Session = Depends(get_db)):
        row = db.get(model, point_id)
        if row is None or row.program_id != program_id:
            raise NotFoundError(path.replace("-", " "), point_id)
        db.delete(row)
        db.commit()
        return MessageOut(detail="Removed")


_make_point_routes("objectives", ProgramObjective, "objectives")
_make_point_routes("features", ProgramFeature, "features")
_make_point_routes("usps", ProgramUSP, "usps")
_make_point_routes("enrollment-steps", ProgramEnrollmentStep, "enrollment_steps")


# ---- Career opportunities: categories, each holding its own dynamic list
# of role bullet points (e.g. "Art & Asset Creation" -> "Junior Concept Artist"). ----

@router.get("/{program_id}/opportunity-categories", response_model=list[OpportunityCategoryOut])
def list_opportunity_categories(program_id: int, db: Session = Depends(get_db)):
    return db.query(ProgramOpportunityCategory).options(
        selectinload(ProgramOpportunityCategory.roles)
    ).filter(ProgramOpportunityCategory.program_id == program_id).order_by(ProgramOpportunityCategory.sort_order).all()


@router.post(
    "/{program_id}/opportunity-categories", response_model=OpportunityCategoryOut, status_code=201,
    dependencies=[Depends(require_permission("program.update"))],
)
def add_opportunity_category(program_id: int, payload: OpportunityCategoryCreate, db: Session = Depends(get_db)):
    _get_program_or_404(db, program_id)
    count = db.query(ProgramOpportunityCategory).filter(ProgramOpportunityCategory.program_id == program_id).count()
    category = ProgramOpportunityCategory(program_id=program_id, name=payload.name, sort_order=count)
    db.add(category)
    db.commit()
    db.refresh(category)
    return category


@router.delete(
    "/{program_id}/opportunity-categories/{category_id}", response_model=MessageOut,
    dependencies=[Depends(require_permission("program.update"))],
)
def remove_opportunity_category(program_id: int, category_id: int, db: Session = Depends(get_db)):
    category = db.get(ProgramOpportunityCategory, category_id)
    if category is None or category.program_id != program_id:
        raise NotFoundError("Opportunity category", category_id)
    db.delete(category)
    db.commit()
    return MessageOut(detail="Removed")


@router.post(
    "/opportunity-categories/{category_id}/roles", response_model=OpportunityRoleOut, status_code=201,
    dependencies=[Depends(require_permission("program.update"))],
)
def add_opportunity_role(category_id: int, payload: OpportunityRoleCreate, db: Session = Depends(get_db)):
    category = db.get(ProgramOpportunityCategory, category_id)
    if category is None:
        raise NotFoundError("Opportunity category", category_id)
    count = db.query(ProgramOpportunityRole).filter(ProgramOpportunityRole.category_id == category_id).count()
    role = ProgramOpportunityRole(category_id=category_id, text=payload.text, sort_order=count)
    db.add(role)
    db.commit()
    db.refresh(role)
    return role


@router.delete(
    "/opportunity-categories/{category_id}/roles/{role_id}", response_model=MessageOut,
    dependencies=[Depends(require_permission("program.update"))],
)
def remove_opportunity_role(category_id: int, role_id: int, db: Session = Depends(get_db)):
    role = db.get(ProgramOpportunityRole, role_id)
    if role is None or role.category_id != category_id:
        raise NotFoundError("Opportunity role", role_id)
    db.delete(role)
    db.commit()
    return MessageOut(detail="Removed")
