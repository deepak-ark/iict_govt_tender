"""One-off migration: widens student_experience.description from VARCHAR(600)
to VARCHAR(1000) so the "Responsibilities & achievements" field can hold up to
1000 characters. Safe to re-run.

Run with: python -m app.scripts.migrate_experience_desc_length
"""
from sqlalchemy import text

from app.db.session import engine


def migrate():
    if engine.dialect.name != "mysql":
        print(f"{engine.dialect.name}: VARCHAR length is not enforced - nothing to do")
        return
    with engine.begin() as conn:
        conn.execute(text("ALTER TABLE student_experience MODIFY COLUMN description VARCHAR(1000) NULL"))
    print("student_experience.description is now VARCHAR(1000)")


if __name__ == "__main__":
    migrate()
