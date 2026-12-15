import secrets
from datetime import datetime, timezone
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db, require_permission, require_role
from app.core.config import settings
from app.core.exceptions import ConflictError, NotFoundError, ValidationAppError

from app.core.security import hash_password
from app.models.academic import Batch, Teacher
from app.models.auth import Role, User, UserRole
from app.models.program import Program
from app.models.student import StudentProfile
from app.api.v1.students import _assert_student_visible_to
from app.schemas.user_management import ManagedUserOut, PasswordResetResponse, UserCreate, UserCreateResponse, UserUpdate
from app.services.email_templates import portal_email_html
from app.services.notifications import send_email
from app.services.programme_links import apply_programme_links
from app.core.time import ist_iso, now_ist

router = APIRouter(prefix="/users", tags=["users"])

MANAGEABLE_ROLES = {"student", "teacher", "tpa"}


def _generate_temp_password() -> str:
    return f"Iict@{secrets.token_urlsafe(6)}"


def _generate_student_code(db: Session) -> str:
    year = now_ist().year
    count = db.query(StudentProfile).count() + 1
    return f"IICT{year}-{count:05d}"


def _out(user: User, role_code: str, profile: StudentProfile | None, teacher: Teacher | None = None) -> ManagedUserOut:
    first, _, last = user.full_name.partition(" ")
    return ManagedUserOut(
        id=user.id, first_name=first or user.full_name, last_name=last, email=user.email, phone=user.phone,
        role_code=role_code, is_active=user.is_active, created_at=ist_iso(user.created_at),
        program_id=profile.program_id if profile else None, batch_id=profile.batch_id if profile else None,
        student_code=profile.student_code if profile else None,
        faculty_type=teacher.faculty_type if teacher else None,
    )


@router.get("", response_model=list[ManagedUserOut], dependencies=[Depends(require_permission("user.view"))])
def list_users(role_code: str | None = None, db: Session = Depends(get_db)):
    query = db.query(User)
    if role_code:
        query = query.join(UserRole).join(Role).filter(Role.code == role_code)
    users = query.order_by(User.id.desc()).all()

    profiles = {p.user_id: p for p in db.query(StudentProfile).all()}
    teachers = {t.user_id: t for t in db.query(Teacher).all()}
    out = []
    for u in users:
        codes = u.role_codes()
        primary_role = next((c for c in codes if c in MANAGEABLE_ROLES), codes[0] if codes else "")
        out.append(_out(u, primary_role, profiles.get(u.id), teachers.get(u.id)))
    return out


def create_account(db: Session, payload: UserCreate) -> tuple[User, StudentProfile | None, str]:
    """Creates the login (and the student profile / teacher row) for one new user and flushes —
    the caller commits. Returns (user, student profile or None, temporary password). Shared by
    the Create User popup and the bulk upload so both follow exactly the same rules."""
    if payload.role_code not in MANAGEABLE_ROLES:
        raise ValidationAppError(f"role_code must be one of {sorted(MANAGEABLE_ROLES)}")
    if db.query(User).filter(User.email == payload.email).first():
        raise ConflictError(f"A user with email '{payload.email}' already exists")

    role = db.query(Role).filter(Role.code == payload.role_code).one_or_none()
    if role is None:
        raise ValidationAppError(f"Unknown role_code '{payload.role_code}'")

    profile: StudentProfile | None = None
    if payload.role_code == "student":
        if not payload.program_id or not payload.batch_id:
            raise ValidationAppError("program_id and batch_id are mandatory when creating a student account")
        if db.get(Program, payload.program_id) is None:
            raise ValidationAppError(f"Program {payload.program_id} does not exist")
        batch = db.get(Batch, payload.batch_id)
        if batch is None:
            raise ValidationAppError(f"Batch {payload.batch_id} does not exist")
        if batch.program_id != payload.program_id:
            raise ValidationAppError(f"Batch '{batch.name}' does not belong to the selected programme")

    student_code = None
    if payload.role_code == "student":
        student_code = (payload.student_code or "").strip() or _generate_student_code(db)
        if db.query(StudentProfile.id).filter(StudentProfile.student_code == student_code).first():
            raise ConflictError(f"Student ID '{student_code}' is already in use by another student.")

    temp_password = _generate_temp_password()
    full_name = f"{payload.first_name} {payload.last_name}".strip()
    user = User(
        email=payload.email, hashed_password=hash_password(temp_password), full_name=full_name,
        phone=payload.phone, is_active=True, is_verified=False,
    )
    db.add(user)
    db.flush()
    db.add(UserRole(user_id=user.id, role_id=role.id))

    if payload.role_code == "student":
        profile = StudentProfile(
            user_id=user.id, student_code=student_code,
            program_id=payload.program_id, batch_id=payload.batch_id,
            first_name=payload.first_name, last_name=payload.last_name,
            phone=payload.phone,
        )
        db.add(profile)
        apply_programme_links(profile, db.get(Program, payload.program_id) if payload.program_id else None)
    elif payload.role_code == "teacher":
        db.add(Teacher(user_id=user.id, faculty_type=payload.faculty_type or "permanent"))
    db.flush()
    return user, profile, temp_password


def send_welcome_email(user: User, first_name: str, role_code: str, temp_password: str) -> bool:
    role_label = {"student": "Student", "teacher": "Faculty", "tpa": "TPA"}[role_code]
    frontend_base_url = settings.FRONTEND_BASE_URL.rstrip("/")
    login_url = f"{frontend_base_url}/login"
    logo_url = f"{frontend_base_url}/assets/images/email-logo.svg"
    return send_email(
        to=user.email,
        subject="Your IICT Resume Portal account is ready",
        body=(
            f"Hi {first_name},\n\n"
            f"An account has been created for you on the IICT Resume Portal as {role_label}.\n\n"
            f"Login email: {user.email}\n"
            f"Temporary password: {temp_password}\n\n"
            f"Login URL: {login_url}\n\n"
            f"Please sign in and change your password as soon as possible.\n\n"
            f"IICT"
        ),
        html_body=portal_email_html(
            greeting_name=first_name,
            title="Your portal account is ready",
            intro=f"An account has been created for you on the IICT Resume Portal as {role_label}.",
            credentials=[
                ("Login email", user.email),
                ("Temporary password", temp_password),
            ],
            action_url=login_url,
            action_label="Log in to the portal",
            logo_url=logo_url,
            note="Please sign in and change your password as soon as possible.",
        ),
    )


@router.post("", response_model=UserCreateResponse, status_code=201, dependencies=[Depends(require_permission("user.create"))])
def create_user(payload: UserCreate, db: Session = Depends(get_db)):
    user, profile, temp_password = create_account(db, payload)
    db.commit()
    db.refresh(user)
    if profile is not None:
        db.refresh(profile)
    sent = send_welcome_email(user, payload.first_name, payload.role_code, temp_password)
    return UserCreateResponse(user=_out(user, payload.role_code, profile), welcome_email_sent=sent, temporary_password=temp_password)


@router.patch("/{user_id}", response_model=ManagedUserOut, dependencies=[Depends(require_permission("user.create"))])
def update_user(user_id: int, payload: UserUpdate, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Edit a Student / Faculty / TPA account: name, login email, phone, active status and,
    for a student, their programme and batch. Same permission as creating a user."""
    user = db.get(User, user_id)
    if user is None:
        raise NotFoundError("User", user_id)
    codes = user.role_codes()
    role_code = next((c for c in codes if c in MANAGEABLE_ROLES), None)
    if role_code is None:
        raise ValidationAppError("Only Student, Faculty and TPA accounts can be edited here.")

    changes = payload.model_dump(exclude_unset=True)

    if "email" in changes and changes["email"] and changes["email"] != user.email:
        if db.query(User).filter(User.email == changes["email"], User.id != user.id).first():
            raise ConflictError(f"A user with email '{changes['email']}' already exists")
        user.email = changes["email"]

    first, _, last = user.full_name.partition(" ")
    new_first = changes.get("first_name") or first or user.full_name
    new_last = changes["last_name"] if changes.get("last_name") is not None else last
    user.full_name = f"{new_first} {new_last}".strip()

    if changes.get("phone"):
        user.phone = changes["phone"]
    if changes.get("is_active") is not None:
        if changes["is_active"] is False and user.id == current_user.id:
            raise ValidationAppError("You can't deactivate your own account.")
        user.is_active = changes["is_active"]

    profile = db.query(StudentProfile).filter(StudentProfile.user_id == user.id).one_or_none()
    if profile is not None:
        profile.first_name, profile.last_name = new_first, new_last
        if changes.get("phone"):
            profile.phone = changes["phone"]  # the Students list shows the profile's phone
        new_code = (changes.get("student_code") or "").strip()
        if new_code and new_code != profile.student_code:
            if db.query(StudentProfile.id).filter(StudentProfile.student_code == new_code, StudentProfile.id != profile.id).first():
                raise ConflictError(f"Student ID '{new_code}' is already in use by another student.")
            profile.student_code = new_code
        if "program_id" in changes or "batch_id" in changes:
            program_id = changes.get("program_id") or profile.program_id
            batch_id = changes.get("batch_id") or profile.batch_id
            if db.get(Program, program_id) is None:
                raise ValidationAppError(f"Program {program_id} does not exist")
            batch = db.get(Batch, batch_id) if batch_id else None
            if batch is None:
                raise ValidationAppError("Choose a batch for this student.")
            if batch.program_id != program_id:
                raise ValidationAppError(f"Batch '{batch.name}' does not belong to the selected programme")
            profile.program_id, profile.batch_id = program_id, batch_id
            apply_programme_links(profile, db.get(Program, program_id))

    teacher = db.query(Teacher).filter(Teacher.user_id == user.id).one_or_none()
    if teacher is not None and changes.get("faculty_type"):
        teacher.faculty_type = changes["faculty_type"]

    db.commit()
    db.refresh(user)
    if profile is not None:
        db.refresh(profile)
    return _out(user, role_code, profile, teacher)


def _issue_new_password(db: Session, user: User) -> PasswordResetResponse:
    """Gives `user` a new temporary password straight away (there is no emailed reset link, since that needs a
    public-facing reset page) and emails it the same way the welcome email does."""
    temp_password = _generate_temp_password()
    user.hashed_password = hash_password(temp_password)
    db.commit()
    frontend_base_url = settings.FRONTEND_BASE_URL.rstrip("/")
    login_url = f"{frontend_base_url}/login"
    logo_url = f"{frontend_base_url}/assets/images/email-logo.svg"

    sent = send_email(
        to=user.email,
        subject="Your IICT Resume  Portal password was reset",
        body=(
            f"Hi {user.full_name},\n\n"
            f"Your password on the IICT Resume  Portal has been reset by an administrator.\n\n"
            f"Login email: {user.email}\n"
            f"New temporary password: {temp_password}\n\n"
            f"Login URL: {login_url}\n\n"
            f"Please sign in and change your password as soon as possible.\n\n"
            f"IICT"
        ),
        html_body=portal_email_html(
            greeting_name=user.full_name,
            title="Your password was reset",
            intro="Your password on the IICT Resume  Portal has been reset by an administrator.",
            credentials=[
                ("Login email", user.email),
                ("New temporary password", temp_password),
            ],
            action_url=login_url,
            action_label="Log in to the portal",
            logo_url=logo_url,
            note="Please sign in and change your password as soon as possible.",
        ),
    )
    return PasswordResetResponse(email_sent=sent, temporary_password=temp_password)


@router.post("/{user_id}/reset-password", response_model=PasswordResetResponse, dependencies=[Depends(require_permission("user.create"))])
def reset_password(user_id: int, db: Session = Depends(get_db)):
    """Admin-triggered reset from User Management."""
    user = db.get(User, user_id)
    if user is None:
        raise NotFoundError("User", user_id)
    return _issue_new_password(db, user)


@router.post(
    "/students/{student_id}/reset-password", response_model=PasswordResetResponse,
    dependencies=[Depends(require_role("super_admin", "admin", "teacher"))],
)
def reset_student_password(student_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Reset from the Students list: an Admin can do it for any student, a Faculty member only for students in the
    batches assigned to them (the same visibility rule as the rest of the Students screen)."""
    profile = db.get(StudentProfile, student_id)
    if profile is None:
        raise NotFoundError("Student", student_id)
    _assert_student_visible_to(current_user, profile, db)
    user = db.get(User, profile.user_id)
    if user is None:
        raise NotFoundError("User", profile.user_id)
    return _issue_new_password(db, user)
