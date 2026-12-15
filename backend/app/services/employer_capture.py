"""Employer capture: every opening should end up with the employers it is about, stored as company records.

A live posting names its employer and is saved with it. An AI-suggested opening names the companies that typically hire
for the role ("Ubisoft India, Rockstar India, Game studios in Bengaluru"); the named companies become employer records
linked to the opening (generic types like "Game studios in Bengaluru" are not employers and are dropped). Each captured
employer is then looked up on its own website by services/employer_enrichment.py.
"""
import re

from sqlalchemy.orm import Session

from app.models.placement import Company, Job, JobEmployer

GENERIC = re.compile(
    r"\b(studios?|companies|company|firms?|agenc(?:y|ies)|startups?|developers?|organi[sz]ations?|teams?|leagues?|divisions?|"
    r"houses?|outsourcing|indie|mobile|educational|digital media|production|various|others?|etc|similar|local|global|top|leading|"
    r"in-house|departments?|publishers?|platforms?|brands?|e-?sports|gaming|game|vfx|animation)\b",
    re.I,
)
TYPE_TAIL = re.compile(r"\b(startups|agencies|companies|firms|organi[sz]ations|teams|developers|publishers|houses|divisions|leagues|vendors|providers)$", re.I)
PLACE_TAIL = re.compile(r"\b(in|across|for|with|from|of)\b\s+[A-Z]", re.I)
KNOWN_SINGLE_WORD_OK = re.compile(r"^[A-Z][A-Za-z0-9&.\-]+(?: [A-Z][A-Za-z0-9&.\-]+){0,4}$")


def clean_name(raw: str) -> str | None:
    """'e.g., Ubisoft India' -> 'Ubisoft India'; 'MPC (Moving Picture Company)' -> 'MPC'; generic descriptions -> None."""
    name = re.sub(r"\([^)]*\)", " ", raw)
    name = re.sub(r"^\s*(e\.g\.?,?|such as|like|including)\s*", "", name, flags=re.I)
    name = re.sub(r"[)\]]", "", name).strip(" .;:-–")
    if len(name) < 2 or len(name) > 60:
        return None
    if PLACE_TAIL.search(name) or TYPE_TAIL.search(name) or not KNOWN_SINGLE_WORD_OK.match(name):
        return None
    # "Rockstar Games", "Electronic Arts India" are real names containing a generic word; reject only when the *whole*
    # name is descriptive (every word generic, or it starts with a generic word).
    words = name.split()
    if GENERIC.match(words[0]) or all(GENERIC.fullmatch(w) for w in words):
        return None
    return name


def named_employers(typical_employers: str | None) -> list[str]:
    names: list[str] = []
    for piece in (typical_employers or "").split(","):
        name = clean_name(piece)
        if name and name.lower() not in (n.lower() for n in names):
            names.append(name)
    return names[:6]


def capture_for_job(db: Session, job: Job) -> list[Company]:
    """Links the named employers of an AI-suggested opening to it (creating the company records). Idempotent."""
    if job.company_id is not None or not job.typical_employers:
        return []
    linked = {link.company_id for link in job.employer_links}
    out: list[Company] = []
    for name in named_employers(job.typical_employers):
        company = db.query(Company).filter(Company.name == name).one_or_none()
        if company is None:
            company = Company(name=name)
            db.add(company)
            db.flush()
        if company.id not in linked:
            db.add(JobEmployer(job_id=job.id, company_id=company.id))
            linked.add(company.id)
        out.append(company)
    db.flush()
    return out
