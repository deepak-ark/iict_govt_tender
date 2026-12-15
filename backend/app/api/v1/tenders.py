"""AI Tender page: start a tender search (Claude AI -> OpenAI -> web search, de-duplicated, graded by potential, stored
and e-mailed), follow its progress, look at earlier runs, and manage who receives the listing by e-mail."""
import json
import re
from datetime import datetime, timedelta

from fastapi import APIRouter, BackgroundTasks, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_db, require_permission
from app.core.exceptions import ConflictError, NotFoundError, ValidationAppError
from app.core.time import now_ist
from app.models.auth import User
from app.models.tender import TenderEmailRecipient, TenderSearchResult, TenderSearchRun
from app.services.tender_pipeline import POTENTIALS, SOURCE_LABELS, STALE_RUN_MINUTES, email_run, execute_run, start_run

router = APIRouter(prefix="/job-finder/tenders", tags=["tenders"])

_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _result_out(r: TenderSearchResult) -> dict:
    return {
        "id": r.id, "title": r.title, "url": r.url, "snippet": r.snippet or "", "source": r.source or "",
        "organization": r.organization, "location": r.location, "published_at": r.published_at,
        "closing_date": r.closing_date, "value": r.value, "reference_no": r.reference_no, "status": r.status,
        "kind": r.kind, "tender_site": r.tender_site, "education_match": r.education_match,
        "potential": r.potential, "potential_reason": r.potential_reason, "found_by": r.found_by.split(","),
    }


def _is_stale(run: TenderSearchRun) -> bool:
    try:
        started = datetime.fromisoformat(run.started_at)
    except ValueError:
        return False
    return run.status == "running" and now_ist() - started > timedelta(minutes=STALE_RUN_MINUTES)


def _run_out(run: TenderSearchRun, *, with_results: bool) -> dict:
    status, stage, error = run.status, run.stage, run.error_message
    if _is_stale(run):  # the server stopped while it was running
        status, stage, error = "failed", "done", error or "The search was interrupted. Please run it again."
    sources = json.loads(run.source_status or "{}")
    out = {
        "id": run.id, "keyword": run.keyword, "status": status, "stage": stage, "error_message": error,
        "started_at": run.started_at, "finished_at": run.finished_at,
        "sources": [{"code": code, "label": label, **sources.get(code, {"status": "pending", "count": 0, "error": None})}
                    for code, label in SOURCE_LABELS.items()],
        "total_found": run.total_found, "duplicates_removed": run.duplicates_removed,
        "counts": {"high": run.high_count, "medium": run.medium_count, "low": run.low_count},
        "email": {"status": run.email_status, "sent": run.email_sent_count, "error": run.email_error},
    }
    if with_results:
        results = [_result_out(r) for r in run.results]
        out["groups"] = [{"potential": p, "tenders": [r for r in results if r["potential"] == p]} for p in POTENTIALS]
    return out


def _run(db: Session, run_id: int) -> TenderSearchRun:
    run = db.get(TenderSearchRun, run_id)
    if run is None:
        raise NotFoundError("Tender search", run_id)
    return run


# ------------------------------------------------------------------ searches

@router.post("/search", response_model=dict, status_code=202)
def start_search(
    payload: dict, background: BackgroundTasks, db: Session = Depends(get_db),
    user: User = Depends(require_permission("placement.view")),
):
    """Starts a search in the background and returns the run; poll GET /runs/{id} until status is not 'running'."""
    keyword = re.sub(r"\s+", " ", str(payload.get("q") or "")).strip()[:120]
    if not keyword:
        raise ValidationAppError("Type a keyword to search tenders, e.g. 'smart classroom' or 'ICT lab'.")
    run = start_run(db, keyword=keyword, user_id=user.id)
    background.add_task(execute_run, run.id)
    return _run_out(run, with_results=False)


@router.get("/runs", response_model=list[dict], dependencies=[Depends(require_permission("placement.view"))])
def list_runs(limit: int = 10, db: Session = Depends(get_db)):
    runs = db.query(TenderSearchRun).order_by(TenderSearchRun.id.desc()).limit(max(1, min(limit, 50))).all()
    return [_run_out(r, with_results=False) for r in runs]


@router.get("/runs/{run_id}", response_model=dict, dependencies=[Depends(require_permission("placement.view"))])
def get_run(run_id: int, db: Session = Depends(get_db)):
    return _run_out(_run(db, run_id), with_results=True)


@router.post("/runs/{run_id}/email", response_model=dict, dependencies=[Depends(require_permission("placement.manage"))])
def resend_run_email(run_id: int, db: Session = Depends(get_db)):
    """E-mails a finished run's listing again (e.g. after adding recipients or fixing the mail settings)."""
    run = _run(db, run_id)
    if run.status == "running" and not _is_stale(run):
        raise ConflictError("This search is still running.")
    email_run(db, run)
    db.commit()
    return _run_out(run, with_results=False)


# ------------------------------------------------------------------ e-mail recipients

def _recipient_out(r: TenderEmailRecipient) -> dict:
    return {"id": r.id, "email": r.email, "name": r.name, "is_active": r.is_active, "send_as": r.send_as}


def _send_as(value) -> str:
    value = str(value or "to").strip().lower()
    if value not in ("to", "cc"):
        raise ValidationAppError("Choose 'to' or 'cc'.")
    return value


@router.get("/recipients", response_model=list[dict], dependencies=[Depends(require_permission("placement.view"))])
def list_recipients(db: Session = Depends(get_db)):
    rows = db.query(TenderEmailRecipient).order_by(TenderEmailRecipient.send_as.desc(), TenderEmailRecipient.email).all()
    return [_recipient_out(r) for r in rows]  # To first, then Cc


@router.post("/recipients", response_model=dict, status_code=201, dependencies=[Depends(require_permission("placement.manage"))])
def add_recipient(payload: dict, db: Session = Depends(get_db)):
    email = str(payload.get("email") or "").strip().lower()
    if not _EMAIL.match(email) or len(email) > 190:
        raise ValidationAppError("Enter a valid e-mail address.")
    if db.query(TenderEmailRecipient).filter(TenderEmailRecipient.email == email).first():
        raise ConflictError(f"{email} is already on the list.")
    name = (str(payload.get("name") or "").strip()[:120]) or None
    recipient = TenderEmailRecipient(email=email, name=name, is_active=True, send_as=_send_as(payload.get("send_as")))
    db.add(recipient)
    db.commit()
    return _recipient_out(recipient)


@router.patch("/recipients/{recipient_id}", response_model=dict, dependencies=[Depends(require_permission("placement.manage"))])
def update_recipient(recipient_id: int, payload: dict, db: Session = Depends(get_db)):
    recipient = db.get(TenderEmailRecipient, recipient_id)
    if recipient is None:
        raise NotFoundError("Recipient", recipient_id)
    if "is_active" in payload:
        recipient.is_active = bool(payload["is_active"])
    if "send_as" in payload:
        recipient.send_as = _send_as(payload["send_as"])
    if "name" in payload:
        recipient.name = (str(payload.get("name") or "").strip()[:120]) or None
    db.commit()
    return _recipient_out(recipient)


@router.delete("/recipients/{recipient_id}", response_model=dict, dependencies=[Depends(require_permission("placement.manage"))])
def delete_recipient(recipient_id: int, db: Session = Depends(get_db)):
    recipient = db.get(TenderEmailRecipient, recipient_id)
    if recipient is None:
        raise NotFoundError("Recipient", recipient_id)
    db.delete(recipient)
    db.commit()
    return {"deleted": True}
