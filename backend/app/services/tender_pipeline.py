"""Education tender pipeline behind the AI Tender page.

1. Fetch, one source after another: Claude AI (web search) -> OpenAI (web search) -> plain web search.
   A source that fails or is not configured is recorded and skipped; the others still run.
2. De-duplicate across the three (same link, same reference number, or the same title from the same body). When two
   sources found the same tender, the earlier source's details win and later sources only fill in what was missing.
3. Grade every tender as high / medium / low potential for the company (AI, with a rule-based fallback). Closed or
   expired tenders are always low.
4. Store the listing (tender_search_runs / tender_search_results) and e-mail it to every active address in
   tender_email_recipients.

It runs in the background (start_run + execute_run) because the three sources together can take a few minutes; the page
polls the run until it is finished.
"""
import json
import re
from collections.abc import Callable
from datetime import date
from difflib import SequenceMatcher
from html import escape
from urllib.parse import parse_qsl, urlencode, urlparse

from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.logging import logger
from app.core.time import now_ist
from app.db.session import SessionLocal
from app.models.tender import TenderEmailRecipient, TenderSearchResult, TenderSearchRun
from app.services import notifications
from app.services.email_templates import LOGO_CID, _layout, logo_bytes

POTENTIALS = ("high", "medium", "low")
POTENTIAL_LABELS = {"high": "High potential", "medium": "Medium potential", "low": "Low potential"}
SOURCE_LABELS = {"claude": "Claude AI", "openai": "OpenAI", "web": "Web search"}
STALE_RUN_MINUTES = 30  # a run still "running" after this was cut off (server restart) and is shown as failed
CATEGORISE_BATCH = 40

COMPANY_BRIEF = (
    "ICT360 (ARK Tech Innovations) is an Indian K-12 and higher-education company. It supplies curricula, digital "
    "content and learning platforms for computational thinking, coding, AI, data science, robotics, IoT, "
    "cybersecurity, STEM / tinkering / ATL labs, ICT and computer labs, smart classrooms, AR/VR, design and maker "
    "education, plus teacher training, assessments and implementation support for schools, school-education "
    "departments, Samagra Shiksha, KVS / NVS, colleges and universities."
)

CATEGORISE_PROMPT = f"""You grade public tenders for this company by how good a business opportunity each one is:
{COMPANY_BRIEF}

Grades:
- "high": the company could bid directly - the tender is for what it supplies (ICT / computer / coding / robotics /
  STEM / AI labs, smart classrooms, digital or curriculum content, edtech platforms, teacher training in these areas)
  for an education buyer, and it is open or the closing date is still ahead.
- "medium": partly relevant - a bundle where these items are one part, a related item (generic IT hardware for
  schools, furniture with lab set-up, skilling programmes), unclear scope, or open status not known.
- "low": not really what the company does, not an education buyer, a news story rather than a tender, or closed.

Reply with JSON only: {{"items": [{{"i": <index>, "potential": "high"|"medium"|"low", "reason": "<max 20 words>"}}]}}
with one entry for every tender you are given."""

_TRACKING_PARAM = re.compile(r"^(utm_|gclid$|fbclid$|ref$|source$)", re.I)


# ------------------------------------------------------------------ helpers

def _now() -> str:
    return now_ist().isoformat(timespec="seconds")


def _url_key(url: str) -> str:
    parsed = urlparse((url or "").strip())
    host = (parsed.hostname or "").lower()
    host = host[4:] if host.startswith("www.") else host
    query = urlencode(sorted((k, v) for k, v in parse_qsl(parsed.query) if not _TRACKING_PARAM.match(k)))
    return f"{host}{parsed.path.rstrip('/').lower()}{'?' + query if query else ''}"


def _words(text: str | None) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", (text or "").lower()))


def _ref_key(ref: str | None) -> str:
    key = re.sub(r"[^a-z0-9]", "", (ref or "").lower())
    return key if len(key) >= 5 else ""


def _similar(a: str, b: str) -> float:
    return SequenceMatcher(None, a, b).ratio() if a and b else 0.0


def _same_tender(a: dict, b: dict) -> bool:
    if _url_key(a["url"]) == _url_key(b["url"]):
        return True
    ref_a, ref_b = _ref_key(a.get("reference_no")), _ref_key(b.get("reference_no"))
    if ref_a and ref_a == ref_b:
        return True
    title_a, title_b = _words(a.get("title")), _words(b.get("title"))
    if len(title_a) < 15 or len(title_b) < 15 or _similar(title_a, title_b) < 0.9:
        return False
    # Similar titles are often generic ("Supply of ICT lab equipment"): any detail both state must also agree.
    if a.get("closing_date") and b.get("closing_date") and a["closing_date"] != b["closing_date"]:
        return False
    org_a, org_b = _words(a.get("organization")), _words(b.get("organization"))
    if org_a and org_b and _similar(org_a, org_b) < 0.7:
        return False
    return True


def deduplicate(batches: list[tuple[str, list[dict]]]) -> tuple[list[dict], int]:
    """Merges the sources' lists (given in priority order). Returns the unique tenders and how many repeats were dropped."""
    unique: list[dict] = []
    dropped = 0
    for code, tenders in batches:
        for raw in tenders:
            if not raw.get("url") or not raw.get("title"):
                continue
            t = {**raw, "found_by": [code]}
            match = next((u for u in unique if _same_tender(u, t)), None)
            if match is None:
                unique.append(t)
                continue
            dropped += 1
            if code not in match["found_by"]:
                match["found_by"].append(code)
            for field in ("organization", "location", "published_at", "closing_date", "value", "reference_no", "snippet"):
                if not match.get(field) and t.get(field):
                    match[field] = t[field]
            if match.get("status") in (None, "unknown") and t.get("status") in ("open", "closed"):
                match["status"] = t["status"]
            match["tender_site"] = bool(match.get("tender_site") or t.get("tender_site"))
            match["education_match"] = bool(match.get("education_match") or t.get("education_match"))
    return unique, dropped


def _expired(t: dict) -> bool:
    if t.get("status") == "closed":
        return True
    try:
        return bool(t.get("closing_date")) and date.fromisoformat(t["closing_date"][:10]) < date.today()
    except ValueError:
        return False


def _rule_grade(t: dict, keyword: str) -> tuple[str, str]:
    """Used when the AI grading is not available."""
    if _expired(t):
        return "low", "Closed or past its closing date."
    text = _words(f"{t.get('title')} {t.get('snippet')}")
    words = [w for w in _words(keyword).split() if len(w) > 2]
    score = 0
    score += 2 if t.get("status") == "open" else 0
    score += 2 if t.get("closing_date") else 0
    score += 1 if t.get("education_match") else 0
    score += 1 if t.get("tender_site") else 0
    score += 1 if t.get("value") else 0
    score += min(len(t.get("found_by") or []) - 1, 2)
    score += 1 if words and all(w in text for w in words) else 0
    score -= 2 if t.get("kind") == "news" else 0
    if score >= 5:
        return "high", "Open, education-related and matches the keyword."
    if score >= 3:
        return "medium", "Related tender; check scope and dates."
    return "low", "Weak match or missing details."


def categorise(tenders: list[dict], keyword: str) -> None:
    """Sets potential + potential_reason on every tender (in place)."""
    ai_grades: dict[int, tuple[str, str]] = {}
    try:
        from app.services.ai.gateway import AIGateway

        gateway = AIGateway()
        for start in range(0, len(tenders), CATEGORISE_BATCH):
            chunk = tenders[start:start + CATEGORISE_BATCH]
            listing = [
                {
                    "i": start + n, "title": t.get("title"), "organization": t.get("organization"),
                    "location": t.get("location"), "closing_date": t.get("closing_date"), "status": t.get("status"),
                    "value": t.get("value"), "kind": t.get("kind"), "summary": (t.get("snippet") or "")[:300],
                }
                for n, t in enumerate(chunk)
            ]
            data = gateway.complete_json(
                CATEGORISE_PROMPT,
                f"Today is {date.today().isoformat()}. Search keyword: {keyword}\nTenders:\n"
                + json.dumps(listing, ensure_ascii=False),
                max_tokens=60 * len(chunk) + 300,
            )
            for item in data.get("items") or []:
                try:
                    i = int(item.get("i"))
                except (TypeError, ValueError):
                    continue
                if item.get("potential") in POTENTIALS:
                    ai_grades[i] = (item["potential"], str(item.get("reason") or "")[:300])
    except Exception as exc:  # noqa: BLE001 - grading must never lose the listing; the rules take over
        logger.warning("tender_categorise_ai_failed keyword={} error={}", keyword, exc)

    for i, t in enumerate(tenders):
        if _expired(t):
            t["potential"], t["potential_reason"] = "low", "Closed or past its closing date."
        elif i in ai_grades:
            t["potential"], t["potential_reason"] = ai_grades[i]
        else:
            t["potential"], t["potential_reason"] = _rule_grade(t, keyword)


def _sort_key(t: dict) -> tuple:
    closing = t.get("closing_date") or "9999-12-31"
    return (POTENTIALS.index(t["potential"]), t.get("status") != "open", closing, -len(t.get("found_by") or []))


# ------------------------------------------------------------------ e-mail

def _tender_rows_html(rows: list[TenderSearchResult]) -> str:
    out = []
    for r in rows:
        meta = " · ".join(escape(x) for x in (
            r.organization, r.location,
            f"Closes {r.closing_date}" if r.closing_date else None,
            r.value, f"Ref: {r.reference_no}" if r.reference_no else None,
        ) if x)
        out.append(
            '<tr><td style="padding:12px 0;border-bottom:1px solid #eef0f3;">'
            f'<a href="{escape(r.url, quote=True)}" style="color:#4c1d95;font-weight:600;text-decoration:none;">{escape(r.title)}</a>'
            + (f'<div style="font-size:13px;color:#42526e;margin-top:3px;">{meta}</div>' if meta else "")
            + (f'<div style="font-size:13px;color:#172b4d;margin-top:4px;">{escape(r.snippet)}</div>' if r.snippet else "")
            + (f'<div style="font-size:12px;color:#6b778c;margin-top:4px;font-style:italic;">{escape(r.potential_reason)}</div>'
               if r.potential_reason else "")
            + f'<div style="font-size:12px;color:#6b778c;margin-top:2px;">{escape(r.source or "")} · found by '
            + escape(", ".join(SOURCE_LABELS.get(s, s) for s in r.found_by.split(",")))
            + "</div></td></tr>"
        )
    return "".join(out)


def build_email(run: TenderSearchRun) -> tuple[str, str, str]:
    """(subject, plain text, html) for a run's listing."""
    groups = {p: [r for r in run.results if r.potential == p] for p in POTENTIALS}
    subject = (f"Education tenders for \"{run.keyword}\": {len(groups['high'])} high, {len(groups['medium'])} medium, "
               f"{len(groups['low'])} low potential")
    colours = {"high": "#047857", "medium": "#b45309", "low": "#6b778c"}

    sections, text = [], [subject, ""]
    for p in POTENTIALS:
        if not groups[p]:
            continue
        sections.append(
            f'<h2 style="margin:22px 0 4px;font-size:17px;color:{colours[p]};">{POTENTIAL_LABELS[p]} ({len(groups[p])})</h2>'
            f'<table role="presentation" width="100%" cellspacing="0" cellpadding="0">{_tender_rows_html(groups[p])}</table>'
        )
        text.append(f"== {POTENTIAL_LABELS[p]} ({len(groups[p])}) ==")
        for r in groups[p]:
            details = ", ".join(x for x in (r.organization, r.location, f"closes {r.closing_date}" if r.closing_date else None) if x)
            text.append(f"- {r.title}" + (f" ({details})" if details else ""))
            text.append(f"  {r.url}")
        text.append("")

    inner = (
        f'<h1 style="margin:0 0 8px;font-size:20px;">Education tenders: {escape(run.keyword)}</h1>'
        f'<p style="margin:0 0 4px;">{len(run.results)} tenders found by Claude AI, OpenAI and web search, duplicates '
        f'removed, grouped by potential.</p>'
        + "".join(sections)
        + '<p style="margin:22px 0 0;font-size:12px;color:#6b778c;">Found and summarised by AI from public web search. '
          "Always check the closing date and eligibility on the official tender document.</p>"
    )
    text.append("Found and summarised by AI from public web search. Always check the closing date and eligibility on "
                "the official tender document.")
    html = _layout(preheader=subject, title=subject, inner_html=inner, logo_src=f"cid:{LOGO_CID}" if logo_bytes() else None)
    return subject, "\n".join(text), html


def email_run(db: Session, run: TenderSearchRun) -> None:
    """E-mails the run's listing as one message: active "to" recipients in To, active "cc" recipients in Cc.
    Records the outcome on the run (email_sent_count = number of addresses it went to)."""
    active = db.query(TenderEmailRecipient).filter(TenderEmailRecipient.is_active.is_(True)).all()
    to = [r.email for r in active if r.send_as != "cc"]
    cc = [r.email for r in active if r.send_as == "cc"]
    if not run.results:
        run.email_status, run.email_sent_count, run.email_error = "skipped", 0, "No tenders found, so nothing was e-mailed."
        return
    if not to:
        run.email_status, run.email_sent_count = "skipped", 0
        run.email_error = ("No active 'To' recipient is set up, so nothing was e-mailed. Mark at least one recipient as To."
                           if cc else "No active e-mail recipients are set up.")
        return

    subject, body, html = build_email(run)
    logo = logo_bytes()
    ok = notifications.send_email(
        to=", ".join(to), cc=cc or None, subject=subject, body=body, html_body=html,
        inline_images={LOGO_CID: logo} if logo else None, from_email=settings.AWS_FROM_EMAIL or None,
    )
    if ok:
        run.email_status, run.email_sent_count, run.email_error = "sent", len(to) + len(cc), None
    else:
        run.email_status, run.email_sent_count, run.email_error = "failed", 0, (notifications.last_error or "Send failed.")[:2000]


# ------------------------------------------------------------------ run

def _sources() -> list[tuple[str, Callable[[str], list[dict]]]]:
    from app.services.tender_ai_search import search_education_tenders_ai
    from app.services.tender_openai_search import search_education_tenders_openai
    from app.services.tender_search import search_education_tenders

    # The order matters: it is the fetch order and the priority when the same tender comes from several sources.
    return [("claude", search_education_tenders_ai), ("openai", search_education_tenders_openai), ("web", search_education_tenders)]


def start_run(db: Session, *, keyword: str, user_id: int | None) -> TenderSearchRun:
    run = TenderSearchRun(
        keyword=keyword, triggered_by_user_id=user_id, status="running", stage="claude", email_status="pending",
        source_status=json.dumps({code: {"status": "pending", "count": 0, "error": None} for code in SOURCE_LABELS}),
        started_at=_now(),
    )
    db.add(run)
    db.commit()
    db.refresh(run)
    return run


def execute_run(run_id: int) -> None:
    """The whole pipeline for one run. Called in the background; opens its own database session."""
    with SessionLocal() as db:
        run = db.get(TenderSearchRun, run_id)
        if run is None:
            return
        try:
            _execute(db, run)
        except Exception as exc:  # noqa: BLE001 - whatever happens, the run must not stay "running"
            logger.exception("tender_pipeline_failed run_id={}", run_id)
            db.rollback()
            run = db.get(TenderSearchRun, run_id)
            run.status, run.stage, run.finished_at = "failed", "done", _now()
            run.error_message = str(exc)[:2000]
            db.commit()


def _execute(db: Session, run: TenderSearchRun) -> None:
    status = json.loads(run.source_status or "{}")
    batches: list[tuple[str, list[dict]]] = []

    for code, fetch in _sources():
        run.stage = code
        db.commit()
        try:
            tenders = fetch(run.keyword) or []
            status[code] = {"status": "ok", "count": len(tenders), "error": None}
            batches.append((code, tenders))
        except Exception as exc:  # noqa: BLE001 - one source failing must not stop the others
            logger.warning("tender_pipeline_source_failed run_id={} source={} error={}", run.id, code, exc)
            status[code] = {"status": "failed", "count": 0, "error": str(exc)[:300]}
        run.source_status = json.dumps(status)
        db.commit()

    run.stage = "dedupe"
    run.total_found = sum(len(t) for _, t in batches)
    unique, run.duplicates_removed = deduplicate(batches)

    run.stage = "categorise"
    db.commit()
    categorise(unique, run.keyword)
    unique.sort(key=_sort_key)

    for rank, t in enumerate(unique):
        run.results.append(TenderSearchResult(
            rank=rank, potential=t["potential"], potential_reason=(t.get("potential_reason") or None),
            title=(t.get("title") or "")[:300], url=t["url"][:1000], snippet=t.get("snippet") or None,
            source=(t.get("source") or "")[:255] or None, found_by=",".join(t["found_by"]),
            organization=(t.get("organization") or None) and str(t["organization"])[:300],
            location=(t.get("location") or None) and str(t["location"])[:255],
            published_at=(t.get("published_at") or None) and str(t["published_at"])[:40],
            closing_date=t.get("closing_date") or None,
            value=(t.get("value") or None) and str(t["value"])[:120],
            reference_no=(t.get("reference_no") or None) and str(t["reference_no"])[:120],
            status=t.get("status") if t.get("status") in ("open", "closed") else "unknown",
            kind=t.get("kind") or "web", tender_site=bool(t.get("tender_site")),
            education_match=bool(t.get("education_match")),
        ))
    run.high_count = sum(t["potential"] == "high" for t in unique)
    run.medium_count = sum(t["potential"] == "medium" for t in unique)
    run.low_count = sum(t["potential"] == "low" for t in unique)
    run.stage = "email"
    db.commit()

    try:
        email_run(db, run)
    except Exception as exc:  # noqa: BLE001 - the listing is saved even if mail fails
        logger.warning("tender_pipeline_email_failed run_id={} error={}", run.id, exc)
        run.email_status, run.email_error = "failed", str(exc)[:2000]

    failed = [c for c, s in status.items() if s["status"] == "failed"]
    run.status = "failed" if len(failed) == len(status) else ("partial" if failed else "success")
    if run.status == "failed":
        run.error_message = "None of the sources could be searched: " + "; ".join(
            f"{SOURCE_LABELS[c]}: {status[c]['error']}" for c in failed)
    run.stage, run.finished_at = "done", _now()
    db.commit()
    logger.info(
        "tender_pipeline_done run_id={} keyword={} found={} unique={} high={} medium={} low={} email={}",
        run.id, run.keyword, run.total_found, len(unique), run.high_count, run.medium_count, run.low_count, run.email_status,
    )
