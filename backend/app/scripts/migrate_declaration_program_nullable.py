"""One-off migration: makes program_declaration_lines.program_id nullable.

The Student Declaration is generic - its statements are stored with program_id = NULL (see
app/services/declarations.py). Databases created before that change still have the column as NOT NULL, so adding or
editing a program fails with "Column 'program_id' cannot be null". Safe to re-run.

Run with: python -m app.scripts.migrate_declaration_program_nullable
"""
from sqlalchemy import text

from app.db.session import engine


def migrate():
    if engine.dialect.name != "mysql":
        print(f"{engine.dialect.name}: nothing to do (the column is created nullable by the model)")
        return
    with engine.begin() as conn:
        conn.execute(text("ALTER TABLE program_declaration_lines MODIFY COLUMN program_id INT NULL"))
    print("program_declaration_lines.program_id is now nullable")


if __name__ == "__main__":
    migrate()
