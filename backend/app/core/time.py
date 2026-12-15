"""Display timestamps in India Standard Time, whatever clock the database uses."""

from datetime import datetime, timedelta, timezone
from typing import Annotated
from zoneinfo import ZoneInfo

from pydantic import AfterValidator

from sqlalchemy import text
from sqlalchemy.orm import Session

IST = ZoneInfo("Asia/Kolkata")

_mysql_ahead_of_utc: timedelta | None = None


def mysql_ahead_of_utc(db: Session) -> timedelta:
    """How far MySQL NOW() is ahead of UTC. created_at is written with NOW(), so this is the zone of stored values."""
    global _mysql_ahead_of_utc
    if _mysql_ahead_of_utc is None:
        seconds = db.execute(text("SELECT TIMESTAMPDIFF(SECOND, UTC_TIMESTAMP(), NOW())")).scalar() or 0
        _mysql_ahead_of_utc = timedelta(seconds=int(seconds))
    return _mysql_ahead_of_utc


def to_ist(dt: datetime | None, *, mysql_ahead_of_utc: timedelta = timedelta(0)) -> datetime | None:
    """A naive database timestamp is a wall clock in the MySQL session zone. Return that same instant in IST."""
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = (dt - mysql_ahead_of_utc).replace(tzinfo=timezone.utc)
    return dt.astimezone(IST)


def naive_to_ist(dt: datetime | None) -> datetime | None:
    """`to_ist` for places with no Session at hand (schemas, serializers): looks the MySQL zone up once and caches it."""
    if dt is None:
        return None
    if dt.tzinfo is None and _mysql_ahead_of_utc is None:
        from app.db.session import SessionLocal  # local import: this module is imported by the db layer's callers

        with SessionLocal() as db:
            mysql_ahead_of_utc(db)
    return to_ist(dt, mysql_ahead_of_utc=_mysql_ahead_of_utc or timedelta(0))


def ist_iso(dt: datetime | None) -> str | None:
    """ISO-8601 string with an explicit +05:30 offset, for hand-built API responses."""
    converted = naive_to_ist(dt)
    return converted.isoformat() if converted else None


def now_ist() -> datetime:
    return datetime.now(IST)


def today_ist():
    return datetime.now(IST).date()


# A datetime field that always serialises as IST with an explicit offset (the browser then never guesses a zone).
ISTDateTime = Annotated[datetime, AfterValidator(naive_to_ist)]
