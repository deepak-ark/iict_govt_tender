"""One-off migration for the Batch/Teacher-assignment model change:
adds Batch.name / Batch.status / Batch.current_teacher_id, backfills
current_teacher_id from the old teacher_batches join table, then lets
create_all add the new batch_assignment_logs table. Written because the
dev DB already has real uploaded/extracted data worth keeping — recreating
it from scratch (the usual `python -m app.scripts.seed` path) would have
wiped it. A real deployment would use `alembic revision --autogenerate`
instead; this script exists only for this SQLite dev database.

Run with: python -m app.scripts.migrate_batch_assignment
"""
from sqlalchemy import text

from app.db.session import engine
from app.models import Base


def migrate():
    with engine.begin() as conn:
        cols = [row[1] for row in conn.execute(text("PRAGMA table_info(batches)"))]

        if "name" not in cols:
            conn.execute(text("ALTER TABLE batches ADD COLUMN name VARCHAR(150) NOT NULL DEFAULT 'Batch'"))
            print("added batches.name")
        if "status" not in cols:
            # SQLAlchemy's default Enum type stores the member *name*
            # ("ACTIVE"), not .value ("active") — match that here or every
            # ORM read of this column raises a LookupError.
            conn.execute(text("ALTER TABLE batches ADD COLUMN status VARCHAR(20) NOT NULL DEFAULT 'ACTIVE'"))
            print("added batches.status")
        else:
            conn.execute(text("UPDATE batches SET status = 'ACTIVE' WHERE status = 'active'"))
        if "current_teacher_id" not in cols:
            conn.execute(text("ALTER TABLE batches ADD COLUMN current_teacher_id INTEGER"))
            print("added batches.current_teacher_id")

        # Backfill current_teacher_id from the old join table, if it still exists.
        table_exists = conn.execute(
            text("SELECT name FROM sqlite_master WHERE type='table' AND name='teacher_batches'")
        ).first()
        if table_exists:
            rows = conn.execute(text("SELECT teacher_id, batch_id FROM teacher_batches")).fetchall()
            for teacher_id, batch_id in rows:
                conn.execute(
                    text("UPDATE batches SET current_teacher_id = :tid WHERE id = :bid AND current_teacher_id IS NULL"),
                    {"tid": teacher_id, "bid": batch_id},
                )
            print(f"backfilled current_teacher_id for {len(rows)} batch(es) from teacher_batches")
            conn.execute(text("DROP TABLE teacher_batches"))
            print("dropped old teacher_batches table")

        # Give the seeded batch a real name instead of the ALTER TABLE default.
        conn.execute(text(
            "UPDATE batches SET name = 'Game Dev Batch 1 (2026)' WHERE code = 'IICT-GAME-2026-01' AND name = 'Batch'"
        ))

    # Creates batch_assignment_logs (and any other net-new table); never
    # touches a table that already exists, so this is safe to re-run.
    Base.metadata.create_all(bind=engine)
    print("migration complete")


if __name__ == "__main__":
    migrate()
