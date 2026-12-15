"""Which "Year of Passing" values a student may pick: their batch year and the
years after it that the programme runs for.

    Batch 2026, 2-year programme   -> 2026, 2027
    Batch 2026, 6-month programme  -> 2026
    Batch 2026, 18-month programme -> 2026, 2027

A programme's duration is free text on Program.duration_label ("2 yrs",
"6 months", "48 Months", "1 YEAR" ...), so it is parsed here. When there's no
batch, or the label can't be read, there's no programme rule to apply and
None is returned - callers then fall back to "not later than this year".
"""
import math
import re

from app.core.time import today_ist

_DURATION = re.compile(r"(\d+(?:\.\d+)?)\s*(y|yr|yrs|year|years|m|mo|mos|month|months)\b", re.IGNORECASE)


def duration_months(label: str | None) -> float | None:
    """'2 yrs' -> 24, '6 months' -> 6, '1.5 years' -> 18; None if it can't be read."""
    if not label:
        return None
    match = _DURATION.search(label)
    if not match:
        return None
    amount = float(match.group(1))
    months = amount * 12 if match.group(2).lower().startswith("y") else amount
    return months if months > 0 else None


def passing_years_for(program, batch) -> list[int] | None:
    """Batch year onwards, one year per (started) year of the programme."""
    if program is None or batch is None or not batch.year:
        return None
    months = duration_months(program.duration_label)
    if months is None:
        return None
    count = max(1, math.ceil(months / 12))
    return [batch.year + i for i in range(count)]


def passing_year_allowed(profile, year: int) -> bool:
    allowed = passing_years_for(profile.program, profile.batch)
    if allowed is not None:
        return year in allowed
    return year <= today_ist().year
