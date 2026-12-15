"""Sends one test email through the configured provider and says plainly why it did not go.

    cd backend
    python -m app.scripts.send_test_email someone@example.com
"""
import sys

from app.core.config import settings
from app.services import notifications


def main() -> int:
    if len(sys.argv) < 2:
        print("usage: python -m app.scripts.send_test_email <recipient email>")
        return 2
    to = sys.argv[1]
    provider = settings.EMAIL_PROVIDER.strip().lower()
    print(f"Provider (EMAIL_PROVIDER): {provider}")
    print(f"From address (NOTIFY_FROM_EMAIL): {settings.NOTIFY_FROM_EMAIL}")

    if provider in {"ses", "aws", "aws_ses", "aws-ses"}:
        missing = [k for k in ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY") if not getattr(settings, k)]
        print(f"Region (AWS_SES_REGION): {settings.AWS_SES_REGION}")
        if missing:
            print(f"NOT CONFIGURED - these are empty in backend/.env: {', '.join(missing)}")
            return 1
    elif provider == "mandrill" and not settings.MANDRILL_API_KEY:
        print("NOT CONFIGURED - MANDRILL_API_KEY is empty in backend/.env")
        return 1
    elif provider in {"azure", "graph", "microsoft_graph"} and not notifications._graph_configured():
        print("NOT CONFIGURED - one of GRAPH_TENANT_ID / GRAPH_CLIENT_ID / GRAPH_CLIENT_SECRET / GRAPH_SENDER_EMAIL is empty")
        return 1

    ok = notifications.send_email(to=to, subject="IICT portal - test email", body="If you can read this, email sending works.")
    print("SENT" if ok else "FAILED - see the error line printed above / in the API log (provider rejected it)")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
