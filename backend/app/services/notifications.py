"""In-app notifications and selectable SES, Mandrill, or Microsoft Graph email delivery."""

import base64
import time
from email.message import EmailMessage

import boto3
import httpx
from botocore.exceptions import BotoCoreError, ClientError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.logging import logger
from app.models.workflow import Notification, NotificationType

_SUCCESS_STATUSES = {"sent", "queued", "scheduled"}
_GRAPH_TOKEN_URL = "https://login.microsoftonline.com/{tenant}/oauth2/v2.0/token"
_GRAPH_SEND_URL = "https://graph.microsoft.com/v1.0/users/{sender}/sendMail"
_cached_graph_token: str | None = None

# Why the most recent send_email() failed - read by callers that record the failure instead of raising it.
last_error: str = ""


def _addresses(to: str) -> list[str]:
    """`to` may be one address or several separated by commas."""
    return [a.strip() for a in (to or "").split(",") if a.strip()]


def _remember(message: str) -> bool:
    global last_error
    last_error = message[:280]
    return False
_cached_graph_token_expires_at = 0.0


def _send_via_mandrill(*, to: str, subject: str, body: str, html_body: str | None = None, inline_images: dict[str, bytes] | None = None,
    attachments: list[tuple[str, bytes, str]] | None = None, reply_to: str | None = None, cc: list[str] | None = None) -> bool:
    if not settings.MANDRILL_API_KEY or not settings.NOTIFY_FROM_EMAIL:
        logger.bind(to=to, subject=subject).warning("email_not_sent (Mandrill not configured)")
        return _remember("Mandrill is not configured.")

    try:
        response = httpx.post(
            f"{settings.MANDRILL_API_BASE.rstrip('/')}/messages/send.json",
            json={
                "key": settings.MANDRILL_API_KEY,
                "message": {
                    "subject": subject,
                    "text": body,
                    **({"html": html_body} if html_body else {}),
                    **({"images": [{"type": "image/png", "name": cid, "content": base64.b64encode(data).decode("ascii")}
                                   for cid, data in inline_images.items()]} if inline_images else {}),
                    **({"attachments": [{"type": mime, "name": name, "content": base64.b64encode(data).decode("ascii")}
                                        for name, data, mime in attachments]} if attachments else {}),
                    **({"headers": {"Reply-To": reply_to}} if reply_to else {}),
                    "from_email": settings.NOTIFY_FROM_EMAIL,
                    "from_name": settings.NOTIFY_FROM_NAME,
                    "to": [{"email": a, "type": "to"} for a in _addresses(to)] + [{"email": c, "type": "cc"} for c in (cc or [])],
                    "preserve_recipients": True,
                },
                "async": False,
            },
            timeout=15,
        )
        response.raise_for_status()
        results = response.json()
        result = results[0] if isinstance(results, list) and results else {}
        if result.get("status") in _SUCCESS_STATUSES:
            return True
        logger.bind(to=to, subject=subject).error(
            "email_rejected: status={} reason={}", result.get("status"), result.get("reject_reason")
        )
        return _remember(f"Mandrill rejected the message ({result.get('status')}: {result.get('reject_reason')}).")
    except (httpx.HTTPError, ValueError) as exc:
        detail = exc.response.text if isinstance(exc, httpx.HTTPStatusError) else str(exc)
        logger.bind(to=to, subject=subject).error("email_send_failed: {}", detail)
        return _remember(f"Mandrill send failed: {detail}")


def _graph_configured() -> bool:
    return bool(
        settings.GRAPH_TENANT_ID
        and settings.GRAPH_CLIENT_ID
        and settings.GRAPH_CLIENT_SECRET
        and settings.GRAPH_SENDER_EMAIL
    )


def _get_graph_token() -> str | None:
    global _cached_graph_token, _cached_graph_token_expires_at
    if _cached_graph_token and time.time() < _cached_graph_token_expires_at:
        return _cached_graph_token

    try:
        response = httpx.post(
            _GRAPH_TOKEN_URL.format(tenant=settings.GRAPH_TENANT_ID),
            data={
                "grant_type": "client_credentials",
                "client_id": settings.GRAPH_CLIENT_ID,
                "client_secret": settings.GRAPH_CLIENT_SECRET,
                "scope": "https://graph.microsoft.com/.default",
            },
            timeout=15,
        )
        response.raise_for_status()
        payload = response.json()
        _cached_graph_token = payload["access_token"]
        _cached_graph_token_expires_at = time.time() + max(int(payload.get("expires_in", 3600)) - 60, 0)
        return _cached_graph_token
    except (httpx.HTTPError, KeyError, ValueError) as exc:
        logger.error("graph_token_fetch_failed: {}", exc)
        return None


def _send_via_azure(*, to: str, subject: str, body: str, html_body: str | None = None, inline_images: dict[str, bytes] | None = None,
    attachments: list[tuple[str, bytes, str]] | None = None, reply_to: str | None = None, cc: list[str] | None = None) -> bool:
    if not _graph_configured():
        logger.bind(to=to, subject=subject).warning("email_not_sent (Azure Graph not configured)")
        return _remember("Microsoft Graph is not configured.")

    token = _get_graph_token()
    if token is None:
        return _remember("Could not sign in to Microsoft Graph (check the client secret).")

    try:
        response = httpx.post(
            _GRAPH_SEND_URL.format(sender=settings.GRAPH_SENDER_EMAIL),
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
            json={
                "message": {
                    "subject": subject,
                    "body": {"contentType": "HTML" if html_body else "Text", "content": html_body or body},
                    "toRecipients": [{"emailAddress": {"address": a}} for a in _addresses(to)],
                    **({"ccRecipients": [{"emailAddress": {"address": c}} for c in cc]} if cc else {}),
                    **({"replyTo": [{"emailAddress": {"address": reply_to}}]} if reply_to else {}),
                    **({"attachments": [
                        *([{
                            "@odata.type": "#microsoft.graph.fileAttachment", "name": f"{cid}.png", "contentType": "image/png",
                            "contentBytes": base64.b64encode(data).decode("ascii"), "isInline": True, "contentId": cid,
                        } for cid, data in inline_images.items()] if (html_body and inline_images) else []),
                        *[{
                            "@odata.type": "#microsoft.graph.fileAttachment", "name": name, "contentType": mime,
                            "contentBytes": base64.b64encode(data).decode("ascii"),
                        } for name, data, mime in (attachments or [])],
                    ]} if ((html_body and inline_images) or attachments) else {}),
                },
                "saveToSentItems": False,
            },
            timeout=15,
        )
        response.raise_for_status()
        return True
    except httpx.HTTPError as exc:
        detail = exc.response.text if isinstance(exc, httpx.HTTPStatusError) else str(exc)
        logger.bind(to=to, subject=subject).error("azure_email_send_failed: {}", detail)
        return _remember(f"Microsoft Graph send failed: {detail}")


def _ses_configured() -> bool:
    return bool(
        settings.AWS_ACCESS_KEY_ID
        and settings.AWS_SECRET_ACCESS_KEY
        and settings.NOTIFY_FROM_EMAIL
    )


def _ses_source(from_email: str | None = None) -> str:
    name = (settings.NOTIFY_FROM_NAME or "").strip()
    email = (from_email or settings.NOTIFY_FROM_EMAIL).strip()
    if not name:
        return email
    return f"{name} <{email}>"


def _send_via_ses(*, to: str, subject: str, body: str, html_body: str | None = None, inline_images: dict[str, bytes] | None = None,
    attachments: list[tuple[str, bytes, str]] | None = None, reply_to: str | None = None, from_email: str | None = None, cc: list[str] | None = None) -> bool:
    if not _ses_configured():
        logger.bind(to=to, subject=subject).warning("email_not_sent (AWS SES not configured)")
        return _remember("AWS SES is not configured.")

    client_kwargs = {
        "region_name": settings.AWS_SES_REGION,
        "aws_access_key_id": settings.AWS_ACCESS_KEY_ID,
        "aws_secret_access_key": settings.AWS_SECRET_ACCESS_KEY,
    }
    if settings.AWS_SESSION_TOKEN:
        client_kwargs["aws_session_token"] = settings.AWS_SESSION_TOKEN

    raw = EmailMessage()
    raw["From"] = _ses_source(from_email)
    raw["To"] = to
    if cc:
        raw["Cc"] = ", ".join(cc)
    raw["Subject"] = subject
    if reply_to:
        raw["Reply-To"] = reply_to
    raw.set_content(body)
    if html_body:
        # plain text for readers that cannot show HTML, the designed version (with the logo inside the message) for the rest
        raw.add_alternative(html_body, subtype="html")
        html_part = raw.get_payload()[-1]
        for cid, data in (inline_images or {}).items():
            html_part.add_related(data, maintype="image", subtype="png", cid=f"<{cid}>", disposition="inline", filename=f"{cid}.png")

    for name, data, mime in attachments or []:
        maintype, _, subtype = mime.partition("/")
        raw.add_attachment(data, maintype=maintype, subtype=subtype or "octet-stream", filename=name)

    # SMTP credentials created in the SES console allow ses:SendRawEmail only.
    message = {
        "Source": (from_email or settings.NOTIFY_FROM_EMAIL).strip(),
        "Destinations": [*_addresses(to), *(cc or [])],
        "RawMessage": {"Data": raw.as_bytes()},
    }
    if settings.AWS_SES_CONFIGURATION_SET:
        message["ConfigurationSetName"] = settings.AWS_SES_CONFIGURATION_SET

    try:
        boto3.client("ses", **client_kwargs).send_raw_email(**message)
        return True
    except (BotoCoreError, ClientError) as exc:
        logger.bind(to=to, subject=subject).error("ses_email_send_failed: {}", exc)
        return _remember(f"AWS SES refused the message: {exc}")


def send_email(*, to: str, subject: str, body: str, html_body: str | None = None, inline_images: dict[str, bytes] | None = None,
    attachments: list[tuple[str, bytes, str]] | None = None, reply_to: str | None = None, from_email: str | None = None, cc: list[str] | None = None) -> bool:
    """Send using the provider selected by EMAIL_PROVIDER. `from_email` overrides the SES sender (other providers ignore it).
    `to` may hold several addresses separated by commas; `cc` adds Cc recipients."""
    provider = settings.EMAIL_PROVIDER.strip().lower()
    if provider in {"ses", "aws", "aws_ses", "aws-ses"}:
        return _send_via_ses(to=to, subject=subject, body=body, html_body=html_body, inline_images=inline_images, attachments=attachments,
                             reply_to=reply_to, from_email=from_email, cc=cc)
    if provider == "mandrill":
        return _send_via_mandrill(to=to, subject=subject, body=body, html_body=html_body, inline_images=inline_images, attachments=attachments, reply_to=reply_to, cc=cc)
    if provider in {"azure", "graph", "microsoft_graph"}:
        return _send_via_azure(to=to, subject=subject, body=body, html_body=html_body, inline_images=inline_images, attachments=attachments, reply_to=reply_to, cc=cc)
    logger.bind(to=to, subject=subject).error("email_not_sent (unsupported provider: {})", provider)
    return _remember(f"Unsupported e-mail provider '{provider}'.")

def notify_user(db: Session, *, user_id: int, type_: NotificationType, title: str, body: str,
                 related_entity_type: str | None = None, related_entity_id: int | None = None) -> Notification:
    notification = Notification(
        user_id=user_id, type=type_, title=title, body=body,
        related_entity_type=related_entity_type, related_entity_id=related_entity_id,
    )
    db.add(notification)
    db.flush()
    return notification


def notify_admins_of_failure(*, subject: str, body: str) -> None:
    """Used by Celery task on_failure handlers — extraction-run and
    resume-extraction failures alike — so ops sees failures without
    tailing worker logs."""
    if not settings.notify_admin_emails_list:
        logger.bind(subject=subject).warning("admin_failure_notification (no admin emails configured): {}", body)
        return
    for admin_email in settings.notify_admin_emails_list:
        send_email(to=admin_email, subject=subject, body=body)
