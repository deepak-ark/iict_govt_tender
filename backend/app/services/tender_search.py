"""Education tender search over the open internet.

The TPO types a keyword (e.g. "smart classroom", "ICT lab", "robotics lab") and we look for public tenders / bids /
RFPs / EOIs in the education domain that match it. No API key is needed: we read two public search pages -
 * DuckDuckGo web search (plain-HTML page): tender portals, government sites, PDFs of notices;
 * Google News search: newspaper coverage of newly floated tenders.
Results are de-duplicated, kept only when they look like a tender, and ranked so education-related ones come first.
Short in-memory caching keeps repeated searches from hitting the providers again.
"""
import email.utils
import re
import time
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
from urllib.parse import parse_qs, quote_plus, unquote, urlparse

import httpx
from bs4 import BeautifulSoup

from app.core.logging import logger

USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"
TIMEOUT = 15
CACHE_SECONDS = 600
MAX_RESULTS = 40

TENDER_WORDS = re.compile(
    r"\btender|\bbid\b|\bbids\b|\bbidding|\be-?procurement|\bprocurement|\brfp\b|\brfq\b|\beoi\b|expression of interest|"
    r"request for proposal|\bnit\b|notice inviting|\bgem\b|empanelment|quotation", re.I,
)
EDU_WORDS = re.compile(
    r"educat|school|vidyalaya|college|universit|student|classroom|smart class|ict lab|\blab\b|laborator|teacher|"
    r"learning|shiksha|samagra|academ|institute|\biit\b|\bnit\b|polytechnic|\biti\b|skill|training|curricul|"
    r"stem|robotic|tinkering|atal|coding|digital|e-?learning|edtech|board|ncert|cbse|kendriya|navodaya", re.I,
)
TENDER_SITES = (
    "eprocure.gov.in", "gem.gov.in", "tendersontime.com", "tender247.com", "tendertiger.com", "bidassist.com",
    "tendersinfo.com", "tenderdetail.com", "nprocure.com", "etenders.gov.in", "mahatenders.gov.in", "tendernews.com",
    "tenderkart.in", "firsttender.com", "tender18.com", "tenderdekho.com", "tendershark.com",
)


@dataclass
class TenderResult:
    title: str
    url: str
    snippet: str
    source: str  # the site the result is from
    published_at: str | None  # ISO date when the feed gives one
    kind: str  # "web" | "news"
    education_match: bool
    tender_site: bool


_cache: dict[str, tuple[float, list[TenderResult]]] = {}


def _clean(html: str | None) -> str:
    text = BeautifulSoup(html or "", "html.parser").get_text(" ", strip=True)
    return re.sub(r"\s+", " ", text).strip()


def _iso(date: str | None) -> str | None:
    if not date:
        return None
    try:
        return email.utils.parsedate_to_datetime(date).isoformat()
    except (TypeError, ValueError):
        return None


def _host(url: str) -> str:
    host = (urlparse(url).hostname or "").lower()
    return host[4:] if host.startswith("www.") else host


def _get(client: httpx.Client, url: str) -> ET.Element | None:
    try:
        resp = client.get(url)
        resp.raise_for_status()
        return ET.fromstring(resp.content)
    except Exception as exc:  # noqa: BLE001 - one provider failing must not break the search
        logger.warning("tender_search_feed_failed url={} error={}", url, exc)
        return None


def _duckduckgo(client: httpx.Client, query: str) -> list[TenderResult]:
    """DuckDuckGo's plain-HTML results page (no API key, no JavaScript)."""
    try:
        resp = client.post("https://html.duckduckgo.com/html/", data={"q": query, "kl": "in-en"})
        resp.raise_for_status()
    except Exception as exc:  # noqa: BLE001 - one provider failing must not break the search
        logger.warning("tender_search_ddg_failed query={} error={}", query, exc)
        return []
    out = []
    for node in BeautifulSoup(resp.text, "html.parser").select(".result"):
        link = node.select_one("a.result__a")
        if link is None or "result--ad" in (node.get("class") or []):
            continue
        url = link.get("href", "")
        if "duckduckgo.com/l/" in url:  # redirect wrapper: the real address is in uddg=
            url = unquote(parse_qs(urlparse(url).query).get("uddg", [""])[0])
        if url.startswith("//"):
            url = "https:" + url
        title = _clean(str(link))
        if not url.startswith("http") or not title:
            continue
        snippet = node.select_one(".result__snippet")
        out.append(TenderResult(
            title=title, url=url, snippet=_clean(str(snippet))[:400] if snippet else "", source=_host(url),
            published_at=None, kind="web", education_match=False, tender_site=False,
        ))
    return out


def _google_news(client: httpx.Client, query: str) -> list[TenderResult]:
    root = _get(client, f"https://news.google.com/rss/search?q={quote_plus(query)}&hl=en-IN&gl=IN&ceid=IN:en")
    out = []
    for item in root.iter("item") if root is not None else []:
        url = (item.findtext("link") or "").strip()
        title = _clean(item.findtext("title"))
        source = (item.findtext("source") or "").strip()
        if source and title.endswith(" - " + source):
            title = title[: -len(source) - 3]
        if not url or not title:
            continue
        out.append(TenderResult(
            title=title, url=url, snippet=_clean(item.findtext("description"))[:400], source=source or _host(url),
            published_at=_iso(item.findtext("pubDate")), kind="news", education_match=False, tender_site=False,
        ))
    return out[:25]


def search_education_tenders(keyword: str) -> list[dict]:
    """Public education-domain tenders matching the keyword, best first."""
    keyword = re.sub(r"\s+", " ", keyword or "").strip()[:120]
    if not keyword:
        return []
    key = keyword.lower()
    hit = _cache.get(key)
    if hit and time.time() - hit[0] < CACHE_SECONDS:
        return [asdict(r) for r in hit[1]]

    queries = [
        (_duckduckgo, f"{keyword} education tender"),
        (_duckduckgo, f"{keyword} school college university tender bid India"),
        (_duckduckgo, f"{keyword} education tender site:gov.in"),
        (_google_news, f"{keyword} education tender"),
    ]
    with httpx.Client(headers={"User-Agent": USER_AGENT, "Accept-Language": "en-IN,en;q=0.9"}, timeout=TIMEOUT,
                      follow_redirects=True) as client, ThreadPoolExecutor(max_workers=len(queries)) as pool:
        batches = list(pool.map(lambda q: q[0](client, q[1]), queries))

    seen: set[str] = set()
    results: list[TenderResult] = []
    words = [w for w in re.findall(r"\w+", key) if len(w) > 2]
    for batch in batches:
        for r in batch:
            norm = r.url.split("#")[0].rstrip("/").lower()
            if norm in seen or r.title.lower() in seen:
                continue
            text = f"{r.title} {r.snippet}"
            r.tender_site = any(r.source == s or r.source.endswith("." + s) for s in TENDER_SITES) or r.source.endswith(".gov.in")
            if not (TENDER_WORDS.search(text) or r.tender_site):
                continue  # not a tender / bid / procurement notice
            r.education_match = bool(EDU_WORDS.search(text))
            seen.update({norm, r.title.lower()})
            results.append(r)

    def score(r: TenderResult) -> tuple:
        text = f"{r.title} {r.snippet}".lower()
        return (r.education_match, sum(w in text for w in words), r.tender_site, r.published_at or "")

    results.sort(key=score, reverse=True)
    results = results[:MAX_RESULTS]
    _cache[key] = (time.time(), results)
    return [asdict(r) for r in results]
