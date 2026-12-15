"""Recreate a generated portfolio site when the database still points at a file that is no longer on disk."""

from app.db.session import SessionLocal
from app.models.student import GeneratedResume, GeneratedResumeKind
from app.models.system import FileAsset
from app.services.file_storage import get_storage
from app.services.resume_render import render_portfolio_html


def restore_website_file(storage_path: str) -> bool:
    """Write the portfolio HTML back to `storage_path` from the student's profile. Returns whether a file was written."""
    db = SessionLocal()
    try:
        asset = db.query(FileAsset).filter(FileAsset.storage_path == storage_path).one_or_none()
        if asset is None:
            return False
        row = (
            db.query(GeneratedResume)
            .filter(
                GeneratedResume.file_asset_id == asset.id,
                GeneratedResume.kind == GeneratedResumeKind.WEBSITE,
            )
            .one_or_none()
        )
        if row is None or row.student is None:
            return False
        html = render_portfolio_html(row.template_code, row.student).encode("utf-8")
        path = get_storage().absolute_path(storage_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(html)
        asset.size_bytes = len(html)
        db.commit()
        return path.is_file()
    finally:
        db.close()
