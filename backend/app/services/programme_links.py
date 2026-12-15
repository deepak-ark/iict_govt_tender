"""GitHub, YouTube, ArtStation and Behance default from the student's programme. The student can edit them on the
Student Form. These helpers copy a program's links onto profiles that don't already have one."""
from sqlalchemy.orm import Session

from app.models.program import Program
from app.models.student import StudentProfile

LINK_FIELDS = ("github_url", "youtube_url", "artstation_url", "behance_url")


def apply_programme_links(profile: StudentProfile, program: Program | None) -> None:
    """Copies the program's links onto blank profile fields. A link the student already set is left alone,
    and a link the program leaves blank is not touched."""
    if program is None:
        return
    for attr in LINK_FIELDS:
        value = getattr(program, attr, None)
        if value and not getattr(profile, attr, None):
            setattr(profile, attr, value)


def sync_program_students(db: Session, program: Program) -> int:
    """After a program's links change: updates every student enrolled in it. Returns how many students were looked at."""
    students = db.query(StudentProfile).filter(StudentProfile.program_id == program.id).all()
    for student in students:
        apply_programme_links(student, program)
    return len(students)
