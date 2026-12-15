"""Education tender search done by OpenAI (Responses API with its built-in web_search tool).

Second source of the tender pipeline (Claude first, then OpenAI, then the plain web search). It uses the same research
brief as the Claude search, so all three sources return the same tender shape.

Nothing is invented: a link is kept when it is one of the pages OpenAI's web search returned or cited. Any other link
is opened once, and dropped if the page does not exist.
Needs OPENAI_API_KEY (AI_API_KEY in .env also works). The model is OPENAI_SEARCH_MODEL, or OPENAI_MODEL when that is empty.
"""
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date

import httpx

from app.core.config import settings
from app.core.exceptions import AIProviderError
from app.core.logging import logger
from app.services.ai.providers.claude_provider import extract_json
from app.services.tender_ai_search import MAX_RESULTS, SYSTEM_PROMPT, TENDER_SITES, _host, _iso_date, _norm

API_URL = "https://api.openai.com/v1/responses"
TIMEOUT = 180
CACHE_SECONDS = 1800
USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"
# These codes mean the page exists but does not serve bots; government portals often answer this way.
_EXISTS_BUT_BLOCKED = {401, 403, 405, 406, 429}

_cache: dict[str, tuple[float, list[dict]]] = {}


def _call(keyword: str, tool_type: str) -> dict:
    body = {
        "model": settings.OPENAI_SEARCH_MODEL or settings.OPENAI_MODEL,
        "instructions": SYSTEM_PROMPT,
        "input": f"Today is {date.today().isoformat()}. Find education tenders for: {keyword}",
        "tools": [{"type": tool_type, "user_location": {"type": "approximate", "country": "IN", "timezone": "Asia/Kolkata"}}],
        "max_output_tokens": 16000,
    }
    if tool_type == "web_search":
        body["include"] = ["web_search_call.action.sources"]  # every page the search returned, not only the cited ones
    resp = httpx.post(
        API_URL,
        headers={"Authorization": f"Bearer {settings.OPENAI_API_KEY}", "Content-Type": "application/json"},
        json=body,
        timeout=TIMEOUT,
    )
    resp.raise_for_status()
    return resp.json()


def _request(keyword: str) -> dict:
    try:
        try:
            return _call(keyword, "web_search")
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code != 400:
                raise
            # Older models only have the preview version of the tool.
            logger.info("tender_openai_search falling back to web_search_preview: {}", exc.response.text[:200])
            return _call(keyword, "web_search_preview")
    except httpx.HTTPStatusError as exc:
        raise AIProviderError(f"OpenAI tender search failed ({exc.response.status_code}): {exc.response.text[:300]}") from exc
    except httpx.HTTPError as exc:
        raise AIProviderError(f"OpenAI tender search failed: {exc}") from exc


def _page_exists(client: httpx.Client, url: str) -> bool:
    try:
        resp = client.head(url)
        if resp.status_code >= 400 and resp.status_code not in _EXISTS_BUT_BLOCKED:
            resp = client.get(url)  # some servers do not answer HEAD
        return resp.status_code < 400 or resp.status_code in _EXISTS_BUT_BLOCKED
    except httpx.HTTPError:
        return False


def search_education_tenders_openai(keyword: str) -> list[dict]:
    """Education tenders for the keyword, found by OpenAI web search. Raises AIProviderError when OpenAI is unavailable."""
    keyword = re.sub(r"\s+", " ", keyword or "").strip()[:120]
    if not keyword:
        return []
    if not settings.OPENAI_API_KEY:
        raise AIProviderError("OpenAI tender search needs OPENAI_API_KEY (or AI_API_KEY) to be configured.")
    key = keyword.lower()
    hit = _cache.get(key)
    if hit and time.time() - hit[0] < CACHE_SECONDS:
        return hit[1]

    started = time.monotonic()
    payload = _request(keyword)
    if payload.get("status") == "incomplete":
        reason = (payload.get("incomplete_details") or {}).get("reason")
        logger.warning("tender_openai_search_incomplete keyword={} reason={}", keyword, reason)

    # Pages the web search really returned or cited.
    found: dict[str, dict] = {}
    text_parts: list[str] = []
    for item in payload.get("output") or []:
        if item.get("type") == "web_search_call":
            for src in ((item.get("action") or {}).get("sources") or []):
                if src.get("url"):
                    found[_norm(src["url"])] = {"url": src["url"], "title": src.get("title")}
        elif item.get("type") == "message":
            for part in item.get("content") or []:
                if part.get("type") == "refusal":
                    raise AIProviderError("OpenAI could not search for this keyword. Try different words.")
                if part.get("type") != "output_text":
                    continue
                text_parts.append(part.get("text", ""))
                for ann in part.get("annotations") or []:
                    if ann.get("type") == "url_citation" and ann.get("url"):
                        found[_norm(ann["url"])] = {"url": ann["url"], "title": ann.get("title")}

    try:
        data = json.loads(extract_json("".join(text_parts)))
    except ValueError as exc:
        raise AIProviderError("OpenAI returned an unreadable answer. Please try again.") from exc

    candidates: list[dict] = []
    seen: set[str] = set()
    for t in data.get("tenders") or []:
        url = (t.get("url") or "").strip()
        if not url.startswith("http") or _norm(url) in seen:
            continue
        seen.add(_norm(url))
        candidates.append(t)

    # A link the search did not return may still be real (OpenAI does not always list every page it read): open it once.
    unverified = [t["url"].strip() for t in candidates if _norm(t["url"]) not in found]
    exists: dict[str, bool] = {}
    if unverified:
        with httpx.Client(headers={"User-Agent": USER_AGENT}, timeout=10, follow_redirects=True) as client, \
                ThreadPoolExecutor(max_workers=8) as pool:
            exists = dict(zip(unverified, pool.map(lambda u: _page_exists(client, u), unverified)))

    results: list[dict] = []
    for t in candidates:
        url = t["url"].strip()
        source = found.get(_norm(url))
        if source is None and not exists.get(url):
            continue  # neither returned by the search nor a page that exists: never show it
        host = _host(url)
        results.append({
            "title": (t.get("title") or (source or {}).get("title") or "").strip()[:300],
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

    logger.info(
        "tender_openai_search keyword={} found_pages={} candidates={} unverified={} tenders={} ms={} usage={}",
        keyword, len(found), len(candidates), len(unverified), len(results), int((time.monotonic() - started) * 1000),
        payload.get("usage"),
    )
    _cache[key] = (time.time(), results)
    return results
