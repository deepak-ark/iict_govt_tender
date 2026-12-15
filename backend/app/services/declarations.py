"""The Student Declaration: one set of statements shared by every program (rows of `program_declaration_lines` with no
program). Adding or editing a program makes sure the default three are present."""
import re

from sqlalchemy.orm import Session

from app.models.program import ProgramDeclarationLine

DEFAULT_DECLARATIONS = [
    "I confirm that all information provided is accurate.",
    "I confirm portfolio and project links are functional and represent my own work.",
    "I consent to IICT sharing my resume with prospective employers for placement.",
]


def _key(text: str) -> str:
    """Case, spacing and trailing punctuation do not make a statement a different one."""
    return re.sub(r"[\s\W_]+", " ", text or "").strip().lower()


def ensure_default_declarations(db: Session) -> int:
    """Adds whichever of the 3 default declarations are missing (all 3 when there are none yet) and never a duplicate
    of one that is already there. Returns how many it added. The caller commits."""
    lines = db.query(ProgramDeclarationLine).filter(ProgramDeclarationLine.program_id.is_(None)).all()
    have = {_key(line.text) for line in lines}
    next_order = max((line.sort_order for line in lines), default=-1) + 1
    added = 0
    for text in DEFAULT_DECLARATIONS:
        if _key(text) in have:
            continue
        db.add(ProgramDeclarationLine(program_id=None, text=text, sort_order=next_order + added))
        have.add(_key(text))
        added += 1
    if added:
        db.flush()
        # keep the defaults in their own order, followed by any other statements an admin may have added
        everything = db.query(ProgramDeclarationLine).filter(ProgramDeclarationLine.program_id.is_(None)).all()
        rank = {_key(t): i for i, t in enumerate(DEFAULT_DECLARATIONS)}
        everything.sort(key=lambda l: (rank.get(_key(l.text), len(rank)), l.sort_order, l.id))
        for i, line in enumerate(everything):
            line.sort_order = i
        db.flush()
    return added
