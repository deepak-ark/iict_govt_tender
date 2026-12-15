"""One-off migration: creates tender_search_runs, tender_search_results and tender_email_recipients, and adds
tender_email_recipients.send_as (To / Cc) when the table was created before that column existed.
Safe to re-run - existing tables and columns are left alone.

Run with:
    python -m app.scripts.migrate_tender_search
    python -m app.scripts.migrate_tender_search --recipient sales@example.com --cc "Ops Team <ops@example.com>"
"""
import argparse
from email.utils import parseaddr

from sqlalchemy import inspect, text

from app.db.session import SessionLocal, engine
from app.models import Base  # noqa: F401 - imports every model so foreign keys resolve
from app.models.tender import TenderEmailRecipient, TenderSearchResult, TenderSearchRun


def migrate(recipients: list[tuple[str, str]]) -> None:
    Base.metadata.create_all(
        bind=engine,
        tables=[TenderSearchRun.__table__, TenderSearchResult.__table__, TenderEmailRecipient.__table__],
    )
    print("tender tables are ready")

    columns = {c["name"] for c in inspect(engine).get_columns("tender_email_recipients")}
    if "send_as" not in columns:
        with engine.begin() as conn:
            conn.execute(text("ALTER TABLE tender_email_recipients ADD COLUMN send_as VARCHAR(2) NOT NULL DEFAULT 'to'"))
        print("added tender_email_recipients.send_as (existing recipients are 'to')")

    with SessionLocal() as db:
        for raw, send_as in recipients:
            name, email = parseaddr(raw)
            email = email.strip().lower()
            if "@" not in email:
                print(f"skipped '{raw}': not an e-mail address")
                continue
            if db.query(TenderEmailRecipient).filter(TenderEmailRecipient.email == email).first():
                print(f"{email} is already a recipient")
                continue
            db.add(TenderEmailRecipient(email=email, name=name or None, is_active=True, send_as=send_as))
            print(f"added recipient {email} ({send_as})")
        db.commit()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--recipient", "--to", action="append", default=[], help="address that gets the listing in To")
    parser.add_argument("--cc", action="append", default=[], help="address that gets the listing in Cc")
    args = parser.parse_args()
    migrate([(a, "to") for a in args.recipient] + [(a, "cc") for a in args.cc])
