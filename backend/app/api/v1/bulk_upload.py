"""Bulk upload for programs, batches and students.

The browser reads the Excel file and sends its rows as JSON; each row is validated and saved
on its own (inside a savepoint), so one bad row never blocks the good ones. Every endpoint
answers with a result per spreadsheet row so the admin can fix and re-upload just the failures.
"""
import re
from datetime import date
from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db, require_permission
from app.api.v1.user_management import create_account, send_welcome_email
from app.core.exceptions import ValidationAppError
from app.models.academic import AssignmentAction, Batch, BatchAssignmentLog, Teacher
from app.models.auth import User
from app.models.program import Program, ProgramOpportunityCategory, ProgramOpportunityRole, ProgramStatus
from app.schemas.academic import BatchCreate
from app.services.declarations import ensure_default_declarations
from app.schemas.program import ProgramCreate
from app.schemas.user_management import UserCreate

router = APIRouter(tags=["bulk-upload"])

MAX_ROWS = 500  # student rows hash a password each, so keep a single upload reasonable


class BulkRowsIn(BaseModel):
    rows: list[dict[str, Any]] = Field(max_length=MAX_ROWS)


class BulkStudentsIn(BulkRowsIn):
    # When set, every student goes into this batch and the program/batch columns are ignored.
    batch_id: int | None = None
    send_emails: bool = False


class BulkRowResult(BaseModel):
    row: int                       # the spreadsheet row (the header is row 1)
    ok: bool
    message: str
    detail: dict[str, str] | None = None


class BulkResultOut(BaseModel):
    total: int
    created: int
    failed: int
    results: list[BulkRowResult]


# ---- helpers ----

def _row_number(row: dict[str, Any], index: int) -> int:
    """The row in the spreadsheet (header = row 1). The browser sends it as `_row` so blank
    lines it skipped don't shift the numbers in the error messages."""
    try:
        return int(row.get("_row") or index + 2)
    except (TypeError, ValueError):
        return index + 2


def _text(row: dict[str, Any], key: str) -> str:
    value = row.get(key)
    return "" if value is None else str(value).strip()


def _blank_to_none(row: dict[str, Any], keys: list[str]) -> dict[str, Any]:
    return {k: (_text(row, k) or None) for k in keys}


def _friendly(exc: Exception) -> str:
    """One readable line for a validation / app error."""
    if isinstance(exc, ValidationError):
        parts = []
        for err in exc.errors():
            field = ".".join(str(p) for p in err["loc"]) or "row"
            parts.append(f"{field}: {err['msg']}")
        return "; ".join(parts)
    detail = getattr(exc, "message", None) or getattr(exc, "detail", None) or str(exc)
    return str(detail.get("message") if isinstance(detail, dict) else detail)


def _summarise(results: list[BulkRowResult]) -> BulkResultOut:
    created = sum(1 for r in results if r.ok)
    return BulkResultOut(total=len(results), created=created, failed=len(results) - created, results=results)


def _find_program(db: Session, code: str, name: str = "") -> Program | None:
    if code:
        found = db.query(Program).filter(func.lower(Program.code) == code.lower()).first()
        if found:
            return found
    if name:
        return db.query(Program).filter(func.lower(Program.name) == name.lower()).first()
    return None


# ---- programs ----

JOB_TARGETS = "Job Targets"


def _split_roles(text: str) -> list[str]:
    """'3D Artist; Animator, VFX Artist' -> ['3D Artist', 'Animator', 'VFX Artist'] (separators: ; , | or a new line)."""
    seen: set[str] = set()
    roles: list[str] = []
    for part in re.split(r"[;,|\n]+", text or ""):
        role = part.strip()
        if not role or role.lower() in seen:
            continue
        if len(role) > 400:
            raise ValidationAppError(f"Career target '{role[:40]}...' is longer than 400 characters")
        seen.add(role.lower())
        roles.append(role)
    return roles


def _add_career_targets(db: Session, program: Program, roles: list[str]) -> int:
    """Puts `roles` under the program's "Job Targets" category (created if missing), skipping any the program already
    has in any category. Returns how many were new."""
    categories = db.query(ProgramOpportunityCategory).filter(ProgramOpportunityCategory.program_id == program.id).all()
    category = next((c for c in categories if c.name.strip().lower() == JOB_TARGETS.lower()), None)
    if category is None:
        category = ProgramOpportunityCategory(program_id=program.id, name=JOB_TARGETS, sort_order=len(categories))
        db.add(category)
        db.flush()
    have = {
        r.text.strip().lower()
        for r in db.query(ProgramOpportunityRole).filter(
            ProgramOpportunityRole.category_id.in_([c.id for c in categories] + [category.id])
        )
    }
    order = db.query(ProgramOpportunityRole).filter(ProgramOpportunityRole.category_id == category.id).count()
    added = 0
    for role in roles:
        if role.lower() in have:
            continue
        db.add(ProgramOpportunityRole(category_id=category.id, text=role, sort_order=order + added))
        have.add(role.lower())
        added += 1
    db.flush()
    return added


@router.post("/programs/bulk", response_model=BulkResultOut, dependencies=[Depends(require_permission("program.create"))])
def bulk_programs(payload: BulkRowsIn, db: Session = Depends(get_db)):
    results: list[BulkRowResult] = []
    seen_codes: set[str] = set()
    seen_names: set[str] = set()
    for index, raw in enumerate(payload.rows):
        number = _row_number(raw, index)
        try:
            data = _blank_to_none(raw, [
                "name", "code", "duration_label", "tagline", "short_description",
                "github_url", "youtube_url", "artstation_url", "behance_url",
            ])
            data["name"], data["code"] = data["name"] or "", data["code"] or ""
            targets = _split_roles(_text(raw, "career_targets"))
            name_clean = (data["name"] or "").strip()
            name_key = name_clean.lower()
            code_clean = (data["code"] or "").strip()
            code_key = code_clean.lower()

            # When name is omitted but code and targets are provided, add targets to the existing program
            if not name_clean and code_key and targets:
                existing = db.query(Program).filter(func.lower(func.trim(Program.code)) == code_key).first()
                if existing is not None:
                    with db.begin_nested():
                        added = _add_career_targets(db, existing, targets)
                    results.append(BulkRowResult(
                        row=number, ok=True,
                        message=f"Added {added} career target(s) to '{existing.name}'",
                    ))
                    continue
                raise ValidationAppError(f"Program with code '{data['code']}' was not found")

            parsed = ProgramCreate(**data)

            # Check if program name already exists in database or in current upload batch
            existing_by_name = (
                db.query(Program).filter(func.lower(func.trim(Program.name)) == name_key).first()
                if name_key else None
            )
            if existing_by_name is not None or name_key in seen_names:
                raise ValidationAppError(f"A program with name '{parsed.name}' already exists")

            # Check if program code already exists in database or in current upload batch
            existing_by_code = (
                db.query(Program).filter(func.lower(func.trim(Program.code)) == code_key).first()
                if code_key else None
            )
            if existing_by_code is not None or code_key in seen_codes:
                raise ValidationAppError(f"A program with code '{parsed.code}' already exists")

            with db.begin_nested():
                program = Program(
                    name=parsed.name, code=parsed.code, duration_label=parsed.duration_label, tagline=parsed.tagline,
                    short_description=parsed.short_description, description=parsed.description, status=ProgramStatus.DRAFT,
                    github_url=parsed.github_url, youtube_url=parsed.youtube_url,
                    artstation_url=parsed.artstation_url, behance_url=parsed.behance_url,
                )
                db.add(program)
                db.flush()
                added = _add_career_targets(db, program, targets) if targets else 0
            seen_names.add(name_key)
            seen_codes.add(code_key)
            extra = f" with {added} career target(s)" if added else ""
            results.append(BulkRowResult(row=number, ok=True, message=f"Created program '{parsed.name}'{extra}"))
        except Exception as exc:  # noqa: BLE001 — each row reports its own problem
            results.append(BulkRowResult(row=number, ok=False, message=_friendly(exc)))
    if any(r.ok for r in results):
        try:
            with db.begin_nested():
                ensure_default_declarations(db)
        except Exception:
            pass
    db.commit()
    return _summarise(results)


# ---- batches ---- 

def _parse_date(text: str, label: str) -> date | None:
    if not text:
        return None
    try:
        return date.fromisoformat(text[:10])
    except ValueError:
        raise ValidationAppError(f"{label} '{text}' is not a valid date (use YYYY-MM-DD)")


@router.post("/batches/bulk", response_model=BulkResultOut, dependencies=[Depends(require_permission("batch.create"))])
def bulk_batches(payload: BulkRowsIn, db: Session = Depends(get_db)):
    results: list[BulkRowResult] = []
    seen: set[tuple[int, str]] = set()
    for index, raw in enumerate(payload.rows):
        number = _row_number(raw, index)
        try:
            program = _find_program(db, _text(raw, "program_code"), _text(raw, "program_name"))
            if program is None:
                raise ValidationAppError(f"Program '{_text(raw, 'program_code') or _text(raw, 'program_name') or '(blank)'}' was not found")
            try:
                year = int(float(_text(raw, "year")))
            except ValueError:
                raise ValidationAppError(f"Year '{_text(raw, 'year')}' is not a number")
            capacity_text = _text(raw, "capacity")
            parsed = BatchCreate(
                program_id=program.id, name=_text(raw, "name"), code=_text(raw, "code"), year=year,
                capacity=int(float(capacity_text)) if capacity_text else None,
                start_date=_parse_date(_text(raw, "start_date"), "Start date"),
                end_date=_parse_date(_text(raw, "end_date"), "End date"),
            )
            key = (program.id, parsed.code.lower())
            if key in seen or db.query(Batch.id).filter(
                Batch.program_id == program.id, func.lower(Batch.code) == parsed.code.lower()
            ).first():
                raise ValidationAppError(f"Batch code '{parsed.code}' already exists in {program.name}")
            with db.begin_nested():
                db.add(Batch(**parsed.model_dump()))
            seen.add(key)
            results.append(BulkRowResult(row=number, ok=True, message=f"Created batch '{parsed.name}' in {program.name}"))
        except Exception as exc:  # noqa: BLE001
            results.append(BulkRowResult(row=number, ok=False, message=_friendly(exc)))
    db.commit()
    return _summarise(results)


# ---- teacher assignments ----

@router.post("/batch-assignments/bulk", response_model=BulkResultOut, dependencies=[Depends(require_permission("teacher.assign"))])
def bulk_assignments(payload: BulkRowsIn, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Assigns each row's teacher to its batch. Same rule as the Assign Teacher popup: a batch held by
    someone else is not taken over (that is Reassign), and assigning a batch to its current teacher is a no-op."""
    results: list[BulkRowResult] = []
    for index, raw in enumerate(payload.rows):
        number = _row_number(raw, index)
        try:
            email = _text(raw, "teacher_email")
            teacher = db.query(Teacher).join(User, User.id == Teacher.user_id).filter(
                func.lower(User.email) == email.lower(),
            ).first() if email else None
            if teacher is None:
                raise ValidationAppError(f"No faculty member with email '{email or '(blank)'}' was found")

            program = _find_program(db, _text(raw, "program_code"), _text(raw, "program_name"))
            if program is None:
                raise ValidationAppError(f"Program '{_text(raw, 'program_code') or _text(raw, 'program_name') or '(blank)'}' was not found")
            batch_key = _text(raw, "batch_code") or _text(raw, "batch_name")
            batch = db.query(Batch).filter(
                Batch.program_id == program.id,
                (func.lower(Batch.code) == batch_key.lower()) | (func.lower(Batch.name) == batch_key.lower()),
            ).first() if batch_key else None
            if batch is None:
                raise ValidationAppError(f"Batch '{batch_key or '(blank)'}' was not found in {program.name}")

            holder = batch.current_teacher
            if batch.current_teacher_id == teacher.id:
                results.append(BulkRowResult(row=number, ok=True, message=f"{teacher.full_name} already has {batch.name} (no change)"))
                continue
            if batch.current_teacher_id is not None:
                raise ValidationAppError(
                    f"{batch.name} is already assigned to {holder.full_name if holder else 'another teacher'} — use Reassign to move it"
                )
            with db.begin_nested():
                batch.current_teacher_id = teacher.id
                db.add(BatchAssignmentLog(
                    batch_id=batch.id, teacher_id=teacher.id, previous_teacher_id=None,
                    action=AssignmentAction.ASSIGNED, performed_by_user_id=current_user.id,
                ))
            results.append(BulkRowResult(row=number, ok=True, message=f"Assigned {teacher.full_name} to {batch.name}"))
        except Exception as exc:  # noqa: BLE001
            results.append(BulkRowResult(row=number, ok=False, message=_friendly(exc)))
    db.commit()
    return _summarise(results)


# ---- students ----

@router.post("/users/bulk-students", response_model=BulkResultOut, dependencies=[Depends(require_permission("user.create"))])
def bulk_students(payload: BulkStudentsIn, db: Session = Depends(get_db)):
    fixed_batch: Batch | None = None
    if payload.batch_id is not None:
        fixed_batch = db.get(Batch, payload.batch_id)
        if fixed_batch is None:
            raise ValidationAppError(f"Batch {payload.batch_id} does not exist")

    results: list[BulkRowResult] = []
    pending_emails: list[tuple[int, Any, str, str]] = []  # (result index, user, first name, temp password)
    for index, raw in enumerate(payload.rows):
        number = _row_number(raw, index)
        try:
            if not _text(raw, "student_code"):
                raise ValidationAppError("Student ID is required")
            if fixed_batch is not None:
                program_id, batch_id = fixed_batch.program_id, fixed_batch.id
            else:
                program = _find_program(db, _text(raw, "program_code"), _text(raw, "program_name"))
                if program is None:
                    raise ValidationAppError(f"Program '{_text(raw, 'program_code') or _text(raw, 'program_name') or '(blank)'}' was not found")
                batch_key = _text(raw, "batch_code") or _text(raw, "batch_name")
                batch = db.query(Batch).filter(
                    Batch.program_id == program.id,
                    (func.lower(Batch.code) == batch_key.lower()) | (func.lower(Batch.name) == batch_key.lower()),
                ).first() if batch_key else None
                if batch is None:
                    raise ValidationAppError(f"Batch '{batch_key or '(blank)'}' was not found in {program.name}")
                program_id, batch_id = program.id, batch.id

            parsed = UserCreate(
                first_name=_text(raw, "first_name"), last_name=_text(raw, "last_name"), email=_text(raw, "email"),
                phone=_text(raw, "phone"), role_code="student", program_id=program_id, batch_id=batch_id,
                student_code=_text(raw, "student_code") or None,
            )
            with db.begin_nested():
                user, profile, temp_password = create_account(db, parsed)
            detail = {
                "email": user.email, "temporary_password": temp_password,
                "student_id": profile.student_code if profile else "",
            }
            results.append(BulkRowResult(row=number, ok=True, message=f"Created student {parsed.first_name} {parsed.last_name}", detail=detail))
            pending_emails.append((len(results) - 1, user, parsed.first_name, temp_password))
        except Exception as exc:  # noqa: BLE001
            results.append(BulkRowResult(row=number, ok=False, message=_friendly(exc)))
    db.commit()

    # Welcome emails go out only after everything is saved, and only if the admin asked for them.
    if payload.send_emails:
        for result_index, user, first_name, temp_password in pending_emails:
            sent = send_welcome_email(user, first_name, "student", temp_password)
            results[result_index].detail["welcome_email_sent"] = "yes" if sent else "no"
    return _summarise(results)
