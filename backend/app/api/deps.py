from collections.abc import Generator

from fastapi import Depends, Header
from sqlalchemy.orm import Session

from app.core.exceptions import PermissionDeniedError, UnauthorizedError
from app.core.security import decode_token
from app.db.session import SessionLocal
from app.models.auth import User


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def get_current_user(
    authorization: str | None = Header(default=None), db: Session = Depends(get_db)
) -> User:
    """Server-side auth check — the actual gate, not the Angular route guard.
    Non-negotiable #1: hiding a menu client-side is never the only check."""
    if not authorization or not authorization.lower().startswith("bearer "):
        raise UnauthorizedError("Missing bearer token")
    token = authorization.split(" ", 1)[1]
    payload = decode_token(token)
    if payload.get("type") != "access":
        raise UnauthorizedError("Not an access token")
    user = db.get(User, int(payload["sub"]))
    if user is None or not user.is_active:
        raise UnauthorizedError("User not found or inactive")
    return user


def require_permission(permission_code: str):
    """FastAPI dependency factory: `Depends(require_permission("program.publish"))`.
    Re-checks against roles.role_permissions on every request — RBAC lives in
    the DB, not in a hardcoded if/else per route."""

    def _checker(user: User = Depends(get_current_user)) -> User:
        if not user.has_permission(permission_code):
            raise PermissionDeniedError(permission_code)
        return user

    return _checker


def require_role(*role_codes: str):
    def _checker(user: User = Depends(get_current_user)) -> User:
        if not (set(user.role_codes()) & set(role_codes)):
            raise PermissionDeniedError(f"role in {role_codes}")
        return user

    return _checker
