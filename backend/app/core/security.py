from datetime import datetime, timedelta, timezone
from typing import Any

import bcrypt
from jose import JWTError, jwt

from app.core.config import settings
from app.core.exceptions import UnauthorizedError

ALGORITHM = "HS256"
_BCRYPT_MAX_BYTES = 72  # bcrypt's own hard limit; passlib's compat layer used to hide this


def hash_password(password: str) -> str:
    # Using the `bcrypt` package directly — passlib's bcrypt backend breaks
    # against bcrypt>=4.1 (its version-sniffing code assumes an attribute
    # newer bcrypt releases removed), so we skip that compatibility layer.
    truncated = password.encode("utf-8")[:_BCRYPT_MAX_BYTES]
    return bcrypt.hashpw(truncated, bcrypt.gensalt()).decode("utf-8")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    truncated = plain_password.encode("utf-8")[:_BCRYPT_MAX_BYTES]
    try:
        return bcrypt.checkpw(truncated, hashed_password.encode("utf-8"))
    except ValueError:
        return False


def _create_token(subject: str, expires_delta: timedelta, extra_claims: dict[str, Any] | None = None) -> str:
    now = datetime.now(timezone.utc)
    payload: dict[str, Any] = {"sub": subject, "iat": now, "exp": now + expires_delta}
    if extra_claims:
        payload.update(extra_claims)
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=ALGORITHM)


def create_access_token(user_id: int, roles: list[str]) -> str:
    return _create_token(
        subject=str(user_id),
        expires_delta=timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES),
        extra_claims={"type": "access", "roles": roles},
    )


def create_refresh_token(user_id: int) -> str:
    return _create_token(
        subject=str(user_id),
        expires_delta=timedelta(minutes=settings.REFRESH_TOKEN_EXPIRE_MINUTES),
        extra_claims={"type": "refresh"},
    )


def create_oauth_state_token(user_id: int, provider: str) -> str:
    """Short-lived, signed `state` value for a third-party OAuth redirect
    (e.g. LinkedIn) — carries which user initiated the flow through a
    round-trip to an external site and back, without any server-side
    session storage. 10 minutes is enough to complete a login dance."""
    return _create_token(
        subject=str(user_id),
        expires_delta=timedelta(minutes=10),
        extra_claims={"type": "oauth_state", "provider": provider},
    )


def decode_token(token: str) -> dict[str, Any]:
    try:
        return jwt.decode(token, settings.SECRET_KEY, algorithms=[ALGORITHM])
    except JWTError as exc:
        raise UnauthorizedError("Invalid or expired token") from exc


def create_password_reset_token(user_id: int, pwd_fingerprint: str) -> str:
    """Signed token valid for 15 minutes, holding user id and current password hash prefix.
    When the password changes, the fingerprint changes, preventing replay."""
    return _create_token(
        subject=str(user_id),
        expires_delta=timedelta(minutes=15),
        extra_claims={"type": "password_reset", "pwh": pwd_fingerprint},
    )


def verify_password_reset_token(token: str) -> tuple[int, str]:
    claims = decode_token(token)
    if claims.get("type") != "password_reset":
        raise UnauthorizedError("Invalid password reset token")
    user_id = int(claims["sub"])
    pwh = str(claims.get("pwh", ""))
    return user_id, pwh

