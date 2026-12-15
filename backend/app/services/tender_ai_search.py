"""Education tender search done by the AI (Claude with Anthropic's server-side web search tool).

The TPO types a keyword (e.g. "smart classroom", "ICT lab"). Claude searches the internet itself, reads the results,
keeps only real education-domain tenders / bids / RFPs / EOIs and returns them as JSON with the details a placement or
business team needs (issuing body, state, closing date, value...).

Nothing is invented: a tender is kept only if its link is one of the pages the web search actually returned.
Needs AI_PROVIDER=claude style credentials (ANTHROPIC_API_KEY); the model is ANTHROPIC_MODEL.
Cost: every web search Claude runs is billed by Anthropic on top of tokens, so searches are capped (MAX_SEARCHES)
and results are cached for CACHE_SECONDS.
"""
import json
import re
import time
from datetime import date
from urllib.parse import urlparse

import httpx

from app.core.config import settings
from app.core.exceptions import AIProviderError
from app.core.logging import logger
from app.services.ai.providers.claude_provider import extract_json

API_URL = "https://api.anthropic.com/v1/messages"
MAX_SEARCHES = 5
MAX_RESUMES = 4  # a long search turn can come back as pause_turn; we let it continue at most this often
TIMEOUT = 180
CACHE_SECONDS = 1800
MAX_RESULTS = 25

TENDER_SITES = (
    "eprocure.gov.in", "gem.gov.in", "tendersontime.com", "tender247.com", "tendertiger.com", "bidassist.com",
    "tendersinfo.com", "tenderdetail.com", "nprocure.com", "etenders.gov.in", "mahatenders.gov.in", "tendernews.com",
    "tenderkart.in", "firsttender.com", "tender18.com", "tenderdekho.com", "tendershark.com",
)

SYSTEM_PROMPT = """You are a tender research assistant for an Indian education company (K-12 and higher-education
curricula, ICT / computer labs, coding, AI, robotics, STEM and tinkering labs, smart classrooms, digital content,
teacher training and similar).

Use the web_search tool to find CURRENT public tenders, bids, RFPs, EOIs, NITs or GeM bids in the EDUCATION domain that
match the user's keyword. Prefer India (central and state government departments, Samagra Shiksha, school / higher
education departments, KVS, NVS, universities, colleges, ITIs, polytechnics, smart-city education projects) and the
official tender portals (eprocure.gov.in, gem.gov.in, state e-procurement sites) plus reliable tender aggregators.
Run a few different searches (for example with words like tender, bid, RFP, EOI, GeM, Samagra Shiksha, state names)
to cover the topic well.

Rules:
- Only include education-domain tenders that match the keyword. Skip unrelated sectors, generic articles, how-to pages,
  job listings and fraud / scandal news.
- Prefer tenders that are open or recently published; skip ones that clearly closed long ago.
- Every "url" MUST be copied exactly from a web search result you received. Never make up or edit a link.
- Never invent details. If the closing date, value, reference number or location is not stated in the search result,
  use null.
- Dates as YYYY-MM-DD when known.

When you have finished searching, reply with ONLY this JSON object and no other text:
{"tenders": [{"title": str, "organization": str|null, "location": str|null, "summary": str,
  "url": str, "published_date": str|null, "closing_date": str|null, "value": str|null, "reference_no": str|null,
  "status": "open"|"closed"|"unknown"}]}
"summary" is one or two plain sentences on what is being procured. List the most relevant tenders first, at most
""" + str(MAX_RESULTS) + " items. If you found nothing suitable, return {\"tenders\": []}."

_cache: dict[str, tuple[float, list[dict]]] = {}


def _host(url: str) -> str:
    host = (urlparse(url).hostname or "").lower()
    return host[4:] if host.startswith("www.") else host


def _iso_date(value) -> str | None:
    """Only a real YYYY-MM-DD date reaches the page (the UI formats it)."""
    match = re.match(r"^\d{4}-\d{2}-\d{2}", str(value or "").strip())
    if not match:
        return None
    try:
        return date.fromisoformat(match.group(0)).isoformat()
    except ValueError:
        return None


def _norm(url: str) -> str:
    return url.split("#")[0].rstrip("/").lower()


def _call(messages: list[dict]) -> dict:
    try:
        resp = httpx.post(
            API_URL,
            headers={
                "x-api-key": settings.ANTHROPIC_API_KEY,
                "anthropic-version": "2023-06-01",
                # If the model declines on a safety classifier, the API retries the request on a fallback model.
                "anthropic-beta": "server-side-fallback-2026-07-01",
                "content-type": "application/json",
            },
            json={
                "model": settings.ANTHROPIC_MODEL,
                "max_tokens": 16000,
                "fallbacks": "default",
                "output_config": {"effort": "medium"},
                "system": SYSTEM_PROMPT,
                "tools": [{
                    "type": "web_search_20260318", "name": "web_search", "max_uses": MAX_SEARCHES,
                    "user_location": {"type": "approximate", "country": "IN", "timezone": "Asia/Kolkata"},
                }],
                "messages": messages,
            },
            timeout=TIMEOUT,
        )
        resp.raise_for_status()
    except httpx.HTTPStatusError as exc:
        raise AIProviderError(f"AI tender search failed ({exc.response.status_code}): {exc.response.text[:300]}") from exc
    except httpx.HTTPError as exc:
        raise AIProviderError(f"AI tender search failed: {exc}") from exc
    return resp.json()


def search_education_tenders_ai(keyword: str) -> list[dict]:
    """Education tenders for the keyword, found and summarised by the AI. Raises AIProviderError when the AI is unavailable."""
    keyword = re.sub(r"\s+", " ", keyword or "").strip()[:120]
    if not keyword:
        return []
    if not settings.ANTHROPIC_API_KEY:
        raise AIProviderError("AI tender search needs ANTHROPIC_API_KEY to be configured.")
    key = keyword.lower()
    hit = _cache.get(key)
    if hit and time.time() - hit[0] < CACHE_SECONDS:
        return hit[1]

    started = time.monotonic()
    messages: list[dict] = [{
        "role": "user",
        "content": f"Today is {date.today().isoformat()}. Find education tenders for: {keyword}",
    }]
    payload = _call(messages)
    for _ in range(MAX_RESUMES):  # long server-side tool turns pause; sending the turn back lets it continue
        if payload.get("stop_reason") != "pause_turn":
            break
        messages.append({"role": "assistant", "content": payload["content"]})
        payload = _call(messages)
    if payload.get("stop_reason") == "pause_turn":
        raise AIProviderError("The AI search took too long. Try a more specific keyword.")
    if payload.get("stop_reason") == "refusal":
        raise AIProviderError("The AI could not search for this keyword. Try different words.")

    # Pages the web search really returned: only these links may be shown.
    found: dict[str, dict] = {}
    text_parts: list[str] = []
    for block in payload.get("content", []):
        if block.get("type") == "web_search_tool_result":
            content = block.get("content")
            if isinstance(content, list):  # an error comes back as a single object instead of a list
                for item in content:
                    if item.get("type") == "web_search_result" and item.get("url"):
                        found[_norm(item["url"])] = item
            else:
                logger.warning("tender_ai_search_tool_error keyword={} error={}", keyword, (content or {}).get("error_code"))
        elif block.get("type") == "text":
            text_parts.append(block.get("text", ""))

    try:
        data = json.loads(extract_json("".join(text_parts)))
    except ValueError as exc:
        raise AIProviderError("The AI returned an unreadable answer. Please try again.") from exc

    results: list[dict] = []
    seen: set[str] = set()
    for t in data.get("tenders") or []:
        url = (t.get("url") or "").strip()
        source = found.get(_norm(url))
        if source is None or _norm(url) in seen:
            continue  # link not from the search results (or a repeat): never show it
        seen.add(_norm(url))
        host = _host(url)
        results.append({
            "title": (t.get("title") or source.get("title") or "").strip()[:300],
            "url": url,
            "snippet": (t.get("summary") or "").strip()[:600],
            "source": host,
            "organization": t.get("organization"),
            "location": t.get("location"),
            "published_at": _iso_date(t.get("published_date")),
            "closing_date": _iso_date(t.get("closing_date")),
            "value": t.get("value"),
            "reference_no": t.get("reference_no"),
            "status": t.get("status") if t.get("status") in ("open", "closed") else "unknown",
            "kind": "ai",
            "education_match": True,
            "tender_site": any(host == s or host.endswith("." + s) for s in TENDER_SITES) or host.endswith(".gov.in"),
        })
        if len(results) >= MAX_RESULTS:
            break

    usage = payload.get("usage") or {}
    searches = (usage.get("server_tool_use") or {}).get("web_search_requests")
    logger.info(
        "tender_ai_search keyword={} web_searches={} found_pages={} tenders={} ms={} input_tokens={} output_tokens={}",
        keyword, searches, len(found), len(results), int((time.monotonic() - started) * 1000),
        usage.get("input_tokens"), usage.get("output_tokens"),
    )
    _cache[key] = (time.time(), results)
    return results
