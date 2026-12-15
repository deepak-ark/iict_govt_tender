"""One-off migration: adds student_experience.proof_asset_id (the optional
supporting document for a work-experience entry) with a foreign key to
file_assets. Safe to re-run — it skips the column if it already exists.

Run with: python -m app.scripts.migrate_experience_proof
"""
from sqlalchemy import inspect, text

from app.db.session import engine


def migrate():
    columns = {c["name"] for c in inspect(engine).get_columns("student_experience")}
    if "proof_asset_id" in columns:
        print("student_experience.proof_asset_id already exists - nothing to do")
        return

    with engine.begin() as conn:
        conn.execute(text("ALTER TABLE student_experience ADD COLUMN proof_asset_id INTEGER NULL"))
        if engine.dialect.name == "mysql":
            conn.execute(text(
                "ALTER TABLE student_experience ADD CONSTRAINT student_experience_proof_asset_fk "
                "FOREIGN KEY (proof_asset_id) REFERENCES file_assets (id)"
            ))
    print("added student_experience.proof_asset_id")


if __name__ == "__main__":
    migrate()
