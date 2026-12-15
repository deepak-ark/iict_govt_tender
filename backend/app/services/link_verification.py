"""Checks every link on a student's profile/CV for reachability and (where
detectable) correct sharing permissions, before a CV counts as
'client-ready' — a standing TPO/HR/placement compliance requirement.
"""
from datetime import datetime, timezone

import httpx
from sqlalchemy.orm import Session

from app.core.logging import logger
from app.models.system import LinkVerificationResult

# Hosts where a 200 response can still mean "access denied" behind a login wall.
_PERMISSION_SENSITIVE_HOSTS = ("drive.google.com", "docs.google.com")


def _check_one(url: str) -> tuple[bool, bool | None, int | None, str | None]:
    try:
        response = httpx.head(url, timeout=15, follow_redirects=True)
        if response.status_code >= 400:
            response = httpx.get(url, timeout=15, follow_redirects=True)
        reachable = response.status_code < 400
        permissions_ok = None
        if any(host in url for host in _PERMISSION_SENSITIVE_HOSTS):
            body = response.text.lower() if reachable else ""
            permissions_ok = reachable and "request access" not in body and "sign in" not in body
        return reachable, permissions_ok, response.status_code, None
    except httpx.HTTPError as exc:
        return False, None, None, str(exc)[:300]


def verify_student_links(db: Session, *, student_id: int, links: dict[str, str | None]) -> list[LinkVerificationResult]:
    """`links` is {link_type: url}; None/empty entries are skipped."""
    results: list[LinkVerificationResult] = []
    for link_type, url in links.items():
        if not url:
            continue
        reachable, permissions_ok, status_code, error = _check_one(url)
        result = LinkVerificationResult(
            student_id=student_id,
            link_type=link_type,
            url=url,
            is_reachable=reachable,
            has_correct_permissions=permissions_ok,
            http_status=status_code,
            error_message=error,
            checked_at=datetime.now(timezone.utc).isoformat(),
        )
        db.add(result)
        results.append(result)
        if not reachable:
            logger.bind(student_id=student_id, link_type=link_type, url=url).warning("dead_link_detected")
    db.flush()
    return results


def all_links_ok(results: list[LinkVerificationResult]) -> bool:
    return all(r.is_reachable and (r.has_correct_permissions is not False) for r in results)
