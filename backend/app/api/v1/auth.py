from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db
from app.core.config import settings
from app.core.exceptions import ConflictError, NotFoundError, UnauthorizedError, ValidationAppError
from app.core.security import (
    create_access_token,
    create_password_reset_token,
    create_refresh_token,
    decode_token,
    hash_password,
    verify_password,
    verify_password_reset_token,
)
from app.models.auth import Role, User, UserRole
from app.schemas.auth import (
    ForgotPasswordRequest,
    ForgotPasswordResponse,
    LoginRequest,
    RefreshRequest,
    RegisterRequest,
    ResetPasswordRequest,
    ResetPasswordResponse,
    TokenResponse,
    UserOut,
    VerifyResetTokenResponse,
)
from app.services.email_templates import portal_email_html
from app.services.email_templates import LOGO_CID, logo_bytes, reset_password_email
from app.services.notifications import send_email

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", response_model=UserOut, status_code=201)
def register(payload: RegisterRequest, db: Session = Depends(get_db)):
    if db.query(User).filter(User.email == payload.email).first():
        raise ConflictError("A user with this email already exists")

    role = db.query(Role).filter(Role.code == payload.role_code).one_or_none()
    if role is None:
        raise ValidationAppError(f"Unknown role_code '{payload.role_code}'")

    user = User(email=payload.email, hashed_password=hash_password(payload.password), full_name=payload.full_name)
    db.add(user)
    db.flush()
    db.add(UserRole(user_id=user.id, role_id=role.id))
    db.commit()
    db.refresh(user)
    return UserOut(id=user.id, email=user.email, full_name=user.full_name, is_active=user.is_active, roles=[role.code])


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == payload.email).one_or_none()
    if user is None or not verify_password(payload.password, user.hashed_password):
        raise UnauthorizedError("Incorrect email or password")
    if not user.is_active:
        raise UnauthorizedError("Account is disabled")

    user.last_login_at = datetime.now(timezone.utc).isoformat()
    db.commit()

    roles = user.role_codes()
    return TokenResponse(
        access_token=create_access_token(user.id, roles),
        refresh_token=create_refresh_token(user.id),
    )


@router.post("/refresh", response_model=TokenResponse)
def refresh(payload: RefreshRequest, db: Session = Depends(get_db)):
    claims = decode_token(payload.refresh_token)
    if claims.get("type") != "refresh":
        raise UnauthorizedError("Not a refresh token")
    user = db.get(User, int(claims["sub"]))
    if user is None or not user.is_active:
        raise UnauthorizedError("User not found or inactive")
    roles = user.role_codes()
    return TokenResponse(
        access_token=create_access_token(user.id, roles),
        refresh_token=create_refresh_token(user.id),
    )


@router.get("/me", response_model=UserOut)
def me(current_user: User = Depends(get_current_user)):
    return UserOut(
        id=current_user.id, email=current_user.email, full_name=current_user.full_name,
        is_active=current_user.is_active, roles=current_user.role_codes(),
    )


@router.post("/forgot-password", response_model=ForgotPasswordResponse)
def forgot_password(payload: ForgotPasswordRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == payload.email).one_or_none()
    if user is None:
        return ForgotPasswordResponse(
            message="If this email is registered in our system, password reset instructions have been sent.",
            email_sent=False,
        )
    if not user.is_active:
        raise UnauthorizedError("Account is disabled")

    pwd_fingerprint = user.hashed_password[:12]
    token = create_password_reset_token(user.id, pwd_fingerprint)
    frontend_base_url = settings.FRONTEND_BASE_URL.rstrip("/")
    reset_url = f"{frontend_base_url}/reset-password?token={token}"
    logo_url = f"{frontend_base_url}/assets/images/email-logo.svg"

    html, text = reset_password_email(name=user.full_name, reset_url=reset_url, minutes=15)
    logo = logo_bytes()
    sent = send_email(
        to=user.email,
        subject="Reset your IICT Resume  Portal password",
        body=text,
        html_body=html,
        inline_images={LOGO_CID: logo} if logo else None,
    )

    return ForgotPasswordResponse(
        message="Password reset instructions have been sent to your email.",
        email_sent=sent,
        reset_token=token if (not sent or settings.DEBUG) else None,
        reset_url=reset_url if (not sent or settings.DEBUG) else None,
    )


@router.get("/verify-reset-token", response_model=VerifyResetTokenResponse)
def verify_reset_token(token: str = Query(..., min_length=10), db: Session = Depends(get_db)):
    try:
        user_id, pwh = verify_password_reset_token(token)
    except Exception:
        return VerifyResetTokenResponse(valid=False, message="Reset link is invalid or has expired.")

    user = db.get(User, user_id)
    if user is None or not user.is_active:
        return VerifyResetTokenResponse(valid=False, message="User account not found or disabled.")

    if user.hashed_password[:12] != pwh:
        return VerifyResetTokenResponse(valid=False, message="This password reset link has already been used.")

    return VerifyResetTokenResponse(valid=True, email=user.email, message="Token is valid.")


@router.post("/reset-password", response_model=ResetPasswordResponse)
def reset_password(payload: ResetPasswordRequest, db: Session = Depends(get_db)):
    try:
        user_id, pwh = verify_password_reset_token(payload.token)
    except Exception:
        raise ValidationAppError("Reset link is invalid or has expired.")

    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise NotFoundError("User not found or inactive")

    if user.hashed_password[:12] != pwh:
        raise ValidationAppError("This password reset link has already been used.")

    user.hashed_password = hash_password(payload.new_password)
    db.commit()

    frontend_base_url = settings.FRONTEND_BASE_URL.rstrip("/")
    login_url = f"{frontend_base_url}/login"
    logo_url = f"{frontend_base_url}/assets/images/email-logo.svg"

    send_email(
        to=user.email,
        subject="Your IICT Resume  Portal password was reset",
        body=(
            f"Hi {user.full_name},\n\n"
            f"Your password on the IICT Resume  Portal was successfully changed.\n\n"
            f"If you did not perform this change, please contact an administrator immediately.\n\n"
            f"Login URL: {login_url}\n\n"
            f"IICT"
        ),
        html_body=portal_email_html(
            greeting_name=user.full_name,
            title="Your password was changed",
            intro="Your password on the IICT Resume  Portal was successfully changed.",
            credentials=[("Login email", user.email)],
            action_url=login_url,
            action_label="Log in to the portal",
            logo_url=logo_url,
            note="If you did not perform this change, please contact an administrator immediately.",
        ),
    )

    return ResetPasswordResponse(
        message="Your password has been successfully reset. You can now sign in with your new password.",
        success=True,
    )

