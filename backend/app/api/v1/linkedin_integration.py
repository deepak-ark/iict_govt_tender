"""LinkedIn "Sign in with LinkedIn" (OpenID Connect) integration.

Two things this can and cannot do, by LinkedIn's own platform design:
- CAN: prove the student owns a real LinkedIn account (an identity check —
  see StudentProfile.linkedin_verified_at).
- CANNOT: fetch that account's public profile URL. LinkedIn's self-serve
  OIDC product (the only thing obtainable without a Talent Solutions
  partner agreement) returns identity claims (name/email/picture) only —
  it never exposes a member's profile slug/URL. The linkedin_url field on
  the student profile stays a field the student fills in themselves.
"""
from datetime import datetime, timezone

import httpx
from fastapi import APIRouter, Depends
from fastapi.responses import RedirectResponse
from jose import JWTError, jwt
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db, require_role
from app.core.config import settings
from app.core.exceptions import ValidationAppError
from app.core.security import ALGORITHM, create_oauth_state_token
from app.models.auth import User
from app.models.student import StudentProfile
from app.models.system import SystemConfig
from app.schemas.integrations import LinkedInAuthorizeUrlOut, LinkedInConfigOut, LinkedInConfigUpdate

router = APIRouter(prefix="/integrations/linkedin", tags=["integrations"])

CLIENT_ID_KEY = "linkedin.client_id"
CLIENT_SECRET_KEY = "linkedin.client_secret"
AUTHORIZE_URL = "https://www.linkedin.com/oauth/v2/authorization"
TOKEN_URL = "https://www.linkedin.com/oauth/v2/accessToken"
USERINFO_URL = "https://api.linkedin.com/v2/userinfo"
SCOPES = "openid profile email"


def _redirect_uri() -> str:
    return f"{settings.API_PUBLIC_BASE_URL}{settings.API_V1_PREFIX}/integrations/linkedin/callback"


def _get_config(db: Session) -> tuple[str | None, str | None]:
    rows = {
        r.key: r.value
        for r in db.query(SystemConfig).filter(SystemConfig.key.in_([CLIENT_ID_KEY, CLIENT_SECRET_KEY]))
    }
    return rows.get(CLIENT_ID_KEY), rows.get(CLIENT_SECRET_KEY)


@router.get("/config", response_model=LinkedInConfigOut, dependencies=[Depends(require_role("super_admin", "admin"))])
def get_linkedin_config(db: Session = Depends(get_db)):
    client_id, client_secret = _get_config(db)
    return LinkedInConfigOut(
        is_configured=bool(client_id and client_secret), client_id=client_id, redirect_uri=_redirect_uri(),
    )


@router.put("/config", response_model=LinkedInConfigOut, dependencies=[Depends(require_role("super_admin", "admin"))])
def update_linkedin_config(payload: LinkedInConfigUpdate, db: Session = Depends(get_db)):
    """Credentials from the org's LinkedIn Developer app — register
    `redirect_uri` (returned below) on that app exactly before saving."""
    for key, value, desc in (
        (CLIENT_ID_KEY, payload.client_id, "LinkedIn OAuth app Client ID"),
        (CLIENT_SECRET_KEY, payload.client_secret, "LinkedIn OAuth app Client Secret"),
    ):
        row = db.query(SystemConfig).filter(SystemConfig.key == key).one_or_none()
        if row is None:
            db.add(SystemConfig(key=key, value=value, description=desc))
        else:
            row.value = value
    db.commit()
    return LinkedInConfigOut(is_configured=True, client_id=payload.client_id, redirect_uri=_redirect_uri())


@router.get("/authorize-url", response_model=LinkedInAuthorizeUrlOut)
def get_authorize_url(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    client_id, client_secret = _get_config(db)
    if not client_id or not client_secret:
        raise ValidationAppError("LinkedIn sign-in isn't configured yet — an admin needs to add the app credentials.")

    state = create_oauth_state_token(current_user.id, provider="linkedin")
    params = {
        "response_type": "code", "client_id": client_id, "redirect_uri": _redirect_uri(),
        "scope": SCOPES, "state": state,
    }
    url = f"{AUTHORIZE_URL}?{httpx.QueryParams(params)}"
    return LinkedInAuthorizeUrlOut(authorize_url=url)


@router.get("/callback")
def linkedin_callback(code: str | None = None, state: str | None = None, error: str | None = None, db: Session = Depends(get_db)):
    """LinkedIn redirects the student's browser straight here — never an
    authenticated call from our own frontend, hence no Authorization header
    and the user identity travels via the signed `state` instead."""
    frontend_target = f"{settings.FRONTEND_BASE_URL}/wizard/contact-links"

    if error or not code or not state:
        return RedirectResponse(f"{frontend_target}?linkedin=error")

    try:
        claims = jwt.decode(state, settings.SECRET_KEY, algorithms=[ALGORITHM])
        if claims.get("type") != "oauth_state" or claims.get("provider") != "linkedin":
            raise ValueError("wrong token type")
        user_id = int(claims["sub"])
    except (JWTError, ValueError, KeyError):
        return RedirectResponse(f"{frontend_target}?linkedin=error")

    client_id, client_secret = _get_config(db)
    if not client_id or not client_secret:
        return RedirectResponse(f"{frontend_target}?linkedin=error")

    try:
        token_resp = httpx.post(
            TOKEN_URL,
            data={
                "grant_type": "authorization_code", "code": code, "redirect_uri": _redirect_uri(),
                "client_id": client_id, "client_secret": client_secret,
            },
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            timeout=15,
        )
        token_resp.raise_for_status()
        access_token = token_resp.json()["access_token"]

        userinfo_resp = httpx.get(USERINFO_URL, headers={"Authorization": f"Bearer {access_token}"}, timeout=15)
        userinfo_resp.raise_for_status()
    except httpx.HTTPError:
        return RedirectResponse(f"{frontend_target}?linkedin=error")

    profile = db.query(StudentProfile).filter(StudentProfile.user_id == user_id).one_or_none()
    if profile is None:
        return RedirectResponse(f"{frontend_target}?linkedin=error")

    profile.linkedin_verified_at = datetime.now(timezone.utc).isoformat()
    db.commit()
    return RedirectResponse(f"{frontend_target}?linkedin=connected")
