"""Employer enrichment: find an employer's official website and the contact details a placement team needs (HR /
careers e-mail, phone, contact person) automatically.

How it works
 1. Website: the saved one, else the employer's own domain from the job's apply link (never a job portal), else the AI
    names the company's official domain and we only keep it after the site is fetched and visibly belongs to the company.
 2. Read the homepage plus its contact / careers / about pages (at most MAX_PAGES), politely: robots.txt is honoured, one
    request at a time, short timeouts, size limits, and no request is ever made to a private or internal address.
 3. Pull candidate e-mails and phone numbers from the pages (mailto:/tel: links, schema.org JSON-LD, visible text).
 4. Ask the AI to choose the right ones and label them (HR/careers, general...). Anything it returns is kept only if it
    literally appears among the candidates found on the pages, so nothing is invented.

The result is stored on the company as JSON (`companies.enrichment`); contact details a TPO typed in by hand always win.
"""
import ipaddress
import json
import re
import socket
from dataclasses import dataclass, field
from datetime import datetime, timezone
from urllib import robotparser
from urllib.parse import urljoin, urlparse

import httpx
from bs4 import BeautifulSoup
from sqlalchemy.orm import Session

from app.core.logging import logger
from app.models.placement import Company, Job
from app.services.ai.gateway import AIGateway

USER_AGENT = "IICT-Placement-Bot/1.0 (+placement@iict.example; employer contact lookup)"
TIMEOUT = 12
MAX_PAGES = 6
MAX_BYTES = 1_000_000
STALE_AFTER_DAYS = 30
RETRY_FAILED_AFTER_DAYS = 7

# Job portals / aggregators: their domain is never the employer's.
NOT_EMPLOYER_HOSTS = (
    "linkedin.com", "naukri.com", "indeed.com", "foundit.in", "monster", "glassdoor.com", "adzuna.", "jooble.org", "instahyre.com",
    "wellfound.com", "internshala.com", "shine.com", "timesjobs.com", "google.com", "greenhouse.io", "lever.co", "workable.com",
    "smartrecruiters.com", "myworkdayjobs.com", "ashbyhq.com", "bamboohr.com", "recruitee.com", "facebook.com", "instagram.com",
)
PAGE_HINTS = ("contact", "career", "job", "join", "recruit", "hiring", "work-with", "work with", "about", "team", "hr")
FALLBACK_PATHS = ("/contact", "/contact-us", "/careers", "/about", "/about-us", "/jobs")
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")
PHONE_RE = re.compile(r"(?<![\w@./])(?:\+\d{1,3}[\s.-]?)?(?:\(?\d{2,5}\)?[\s.-]?)\d{3,5}[\s.-]?\d{3,5}(?!\d)")
NOT_FOR_RESUMES = re.compile(
    r"fraud|abuse|privacy|legal|press|media|investor|compliance|security|accessib|gdpr|dpo|noreply|no-reply|donotreply|do-not-reply|"
    r"unsubscribe|webmaster|postmaster|spam|copyright|dmca|complaint|grievance|whistle|ethics|report|billing|invoice|accounts?$|"
    r"payment|sponsor|advertis|partnership|marketing|newsletter|feedback|testimonial|events?$|customerservice|helpdesk",
    re.I,
)
JUNK_EMAIL = ("example.com", "sentry", "wixpress", "domain.com", "email.com", "yourcompany", "yourdomain", ".png", ".jpg", ".gif", ".webp", ".svg")
HR_WORDS = ("hr", "career", "job", "recruit", "talent", "hiring", "people", "join", "work", "resume", "cv")
GENERAL_WORDS = ("info", "contact", "hello", "office", "enquir", "inquir", "support", "admin", "mail", "reach", "connect")


@dataclass
class Page:
    url: str
    html: str
    text: str


@dataclass
class EnrichmentResult:
    status: str  # found | none | failed
    website: str | None = None
    emails: list[dict] = field(default_factory=list)  # {"email", "kind", "page"}
    phones: list[str] = field(default_factory=list)
    contact_name: str | None = None
    contact_title: str | None = None
    address: str | None = None
    pages: list[str] = field(default_factory=list)
    confidence: str | None = None
    note: str | None = None

    def to_json(self) -> str:
        return json.dumps(self.__dict__)


# ------------------------------------------------------------------ safe fetching
def _public_host(host: str) -> bool:
    """False for anything that resolves to a private, loopback, link-local or otherwise non-public address."""
    try:
        infos = socket.getaddrinfo(host, None)
    except OSError:
        return False
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast or ip.is_unspecified:
            return False
    return True


def _allowed(url: str) -> bool:
    parts = urlparse(url)
    return parts.scheme in ("http", "https") and bool(parts.hostname) and parts.port in (None, 80, 443) and _public_host(parts.hostname)


def _same_site(a: str, b: str) -> bool:
    ha, hb = (urlparse(a).hostname or "").lower().removeprefix("www."), (urlparse(b).hostname or "").lower().removeprefix("www.")
    return ha == hb or ha.endswith("." + hb) or hb.endswith("." + ha)


class _Fetcher:
    def __init__(self):
        self.client = httpx.Client(headers={"User-Agent": USER_AGENT, "Accept": "text/html,application/xhtml+xml"}, timeout=TIMEOUT)
        self._robots: dict[str, robotparser.RobotFileParser | None] = {}

    def close(self):
        self.client.close()

    def _robots_ok(self, url: str) -> bool:
        parts = urlparse(url)
        origin = f"{parts.scheme}://{parts.netloc}"
        if origin not in self._robots:
            parser = robotparser.RobotFileParser()
            try:
                if _allowed(origin + "/robots.txt"):
                    r = self.client.get(origin + "/robots.txt", follow_redirects=False)
                    parser.parse(r.text.splitlines() if r.status_code == 200 else [])
                else:
                    parser = None
            except httpx.HTTPError:
                parser.parse([])
            self._robots[origin] = parser
        parser = self._robots[origin]
        return parser is not None and parser.can_fetch(USER_AGENT, url)

    def get(self, url: str) -> Page | None:
        """One page, following at most 3 redirects, each re-checked. None if anything about it is not allowed or fails."""
        try:
            for _ in range(4):
                if not _allowed(url) or not self._robots_ok(url):
                    return None
                with self.client.stream("GET", url, follow_redirects=False) as r:
                    if r.status_code in (301, 302, 303, 307, 308) and r.headers.get("location"):
                        url = urljoin(url, r.headers["location"])
                        continue
                    if r.status_code != 200 or "html" not in r.headers.get("content-type", "").lower():
                        return None
                    body = b""
                    for chunk in r.iter_bytes():
                        body += chunk
                        if len(body) > MAX_BYTES:
                            break
                html = body.decode(r.encoding or "utf-8", errors="replace")
                soup = BeautifulSoup(html, "lxml")
                for tag in soup(["script", "style", "noscript", "svg"]):
                    if tag.name == "script" and tag.get("type") == "application/ld+json":
                        continue
                    tag.decompose()
                text = "\n".join(line.strip() for line in soup.get_text(separator="\n").splitlines() if line.strip())
                return Page(url=url, html=html, text=text[:6000])
        except (httpx.HTTPError, ValueError, UnicodeError) as exc:
            logger.bind(url=url).debug("enrichment_fetch_failed: {}", exc)
        return None


# ------------------------------------------------------------------ website resolution
def _host_is_employer(url: str | None) -> bool:
    host = (urlparse(url or "").hostname or "").lower()
    return bool(host) and not any(h in host for h in NOT_EMPLOYER_HOSTS)


def _name_tokens(name: str) -> list[str]:
    stop = {"pvt", "ltd", "limited", "private", "inc", "llp", "india", "technologies", "technology", "studios", "studio", "the", "and", "co"}
    return [t for t in re.findall(r"[a-z0-9]+", name.lower()) if len(t) > 2 and t not in stop] or re.findall(r"[a-z0-9]+", name.lower())


def _looks_like(page: Page, company_name: str) -> bool:
    """Strict identity check for a website the AI guessed: the company's name must appear in the domain or in the page's
    title / site name / main heading - merely being mentioned somewhere in the text (a client logo, a news item) is not enough."""
    soup = BeautifulSoup(page.html, "lxml")
    identity = [urlparse(page.url).hostname or ""]
    if soup.title and soup.title.string:
        identity.append(soup.title.string)
    for meta in soup.find_all("meta", attrs={"property": "og:site_name"}) + soup.find_all("meta", attrs={"name": "application-name"}):
        identity.append(meta.get("content", ""))
    h1 = soup.find("h1")
    if h1:
        identity.append(h1.get_text(" ", strip=True))
    haystack = re.sub(r"[^a-z0-9]+", "", " ".join(identity).lower())
    tokens = _name_tokens(company_name)
    return bool(tokens) and tokens[0] in haystack


def _ai_guess_website(company_name: str, location: str | None) -> str | None:
    try:
        data = AIGateway().complete_json(
            "You identify a company's official website. Return ONLY JSON: {\"website\": \"https://...\" | null}. "
            "Give the official corporate website only if you are confident it is that exact company (not a job portal, "
            "directory or social profile); otherwise null. Never guess.",
            f"COMPANY: {company_name}\nLOCATION: {location or 'India'}",
            max_tokens=100,
        )
    except Exception as exc:  # noqa: BLE001 - an AI hiccup must not stop enrichment
        logger.warning("employer_website_guess_failed: {}", exc)
        return None
    site = str(data.get("website") or "").strip()
    return site if site.startswith("http") and _host_is_employer(site) else None


def resolve_website(fetcher: _Fetcher, company: Company, job: Job | None) -> tuple[str | None, Page | None]:
    candidates: list[str] = []
    if company.website:
        candidates.append(company.website if company.website.startswith("http") else "https://" + company.website)
    if job is not None and _host_is_employer(job.application_url):
        origin = urlparse(job.application_url)
        candidates.append(f"{origin.scheme}://{origin.netloc}")
    for url in candidates:
        page = fetcher.get(url)
        if page is not None:
            return page.url, page
    guess = _ai_guess_website(company.name, job.location if job else None)
    if guess:
        page = fetcher.get(guess)
        if page is not None and _looks_like(page, company.name):
            return page.url, page
    return None, None


# ------------------------------------------------------------------ crawling + candidates
def _pick_links(home: Page) -> list[str]:
    soup = BeautifulSoup(home.html, "lxml")
    scored: list[tuple[int, str]] = []
    for a in soup.find_all("a", href=True):
        href = a["href"].strip()
        if href.startswith(("mailto:", "tel:", "#", "javascript:")):
            continue
        url = urljoin(home.url, href).split("#")[0]
        if not _same_site(url, home.url) or url.rstrip("/") == home.url.rstrip("/"):
            continue
        label = (a.get_text(" ", strip=True) + " " + urlparse(url).path).lower()
        score = sum(2 if h in ("contact", "career", "recruit", "hiring") else 1 for h in PAGE_HINTS if h in label)
        if score:
            scored.append((score, url))
    scored.sort(key=lambda t: -t[0])
    picked: list[str] = []
    for _, url in scored:
        if url not in picked:
            picked.append(url)
    for path in FALLBACK_PATHS:
        url = urljoin(home.url, path)
        if url not in picked:
            picked.append(url)
    return picked


def crawl(fetcher: _Fetcher, home: Page) -> list[Page]:
    pages = [home]
    for url in _pick_links(home):
        if len(pages) >= MAX_PAGES:
            break
        page = fetcher.get(url)
        if page is not None and all(page.url != p.url for p in pages):
            pages.append(page)
    return pages


def _clean_email(raw: str) -> str | None:
    email = raw.strip().strip(".,;:()<>[]\"'").lower()
    if not EMAIL_RE.fullmatch(email) or any(j in email for j in JUNK_EMAIL) or NOT_FOR_RESUMES.search(email.split("@")[0]):
        return None
    return email


def _jsonld_contacts(html: str) -> tuple[list[str], list[str]]:
    emails, phones = [], []
    for tag in BeautifulSoup(html, "lxml").find_all("script", attrs={"type": "application/ld+json"}):
        try:
            data = json.loads(tag.string or "")
        except (ValueError, TypeError):
            continue
        stack = data if isinstance(data, list) else [data]
        while stack:
            node = stack.pop()
            if isinstance(node, list):
                stack.extend(node)
            elif isinstance(node, dict):
                for key, value in node.items():
                    if key == "email" and isinstance(value, str):
                        emails.append(value.replace("mailto:", ""))
                    elif key == "telephone" and isinstance(value, str):
                        phones.append(value)
                    elif isinstance(value, (dict, list)):
                        stack.append(value)
    return emails, phones


def _belongs(email: str, website: str, company_name: str) -> bool:
    domain = email.split("@")[1]
    if _same_site("https://" + domain, website):
        return True
    label = re.sub(r"[^a-z0-9]", "", domain.split(".")[0])
    site = re.sub(r"[^a-z0-9]", "", (urlparse(website).hostname or "").removeprefix("www.").split(".")[0])
    stems = [label for label in [site] + _name_tokens(company_name) if len(label) >= 4]
    return len(label) >= 4 and any(label in t or t in label for t in stems)


def candidates(pages: list[Page]) -> tuple[dict[str, str], dict[str, str]]:
    """{email: page_url}, {phone: page_url} - everything that literally appears on the pages."""
    emails: dict[str, str] = {}
    phones: dict[str, str] = {}
    for page in pages:
        soup = BeautifulSoup(page.html, "lxml")
        found_emails = [a["href"][7:].split("?")[0] for a in soup.find_all("a", href=re.compile(r"^mailto:", re.I))]
        found_phones = [a["href"][4:] for a in soup.find_all("a", href=re.compile(r"^tel:", re.I))]
        ld_e, ld_p = _jsonld_contacts(page.html)
        found_emails += ld_e + EMAIL_RE.findall(page.text)
        found_phones += ld_p
        for raw in found_emails:
            email = _clean_email(raw)
            if email:
                emails.setdefault(email, page.url)
        for raw in found_phones + [m.group(0) for m in PHONE_RE.finditer(page.text) if len(re.sub(r"\D", "", m.group(0))) >= 10]:
            phone = re.sub(r"\s+", " ", raw.strip())
            digits = re.sub(r"\D", "", phone)
            if 10 <= len(digits) <= 13:
                phones.setdefault(phone, page.url)
    return emails, phones


def _kind(email: str) -> str:
    local = email.split("@")[0]
    if any(w in local for w in HR_WORDS):
        return "hr"
    if any(w in local for w in GENERAL_WORDS):
        return "general"
    return "other"


# ------------------------------------------------------------------ AI selection
AI_SYSTEM = """You help a college placement office find who to send student resumes to. You get text from a company's own \
website pages and lists of candidate e-mail addresses and phone numbers found on them. Choose from ONLY those candidates \
- never invent or alter a value. Return ONLY JSON: {"emails": [{"email": str, "kind": "hr"|"general"|"other"}], \
"phone": str|null, "contact_name": str|null, "contact_title": str|null, "address": str|null, "confidence": "high"|"medium"|"low"}. \
"hr" = careers/recruitment/HR/talent/jobs mailbox or the recruiting contact (never fraud-report, privacy, legal, press, support or accessibility mailboxes); "general" = main enquiry mailbox. List the best \
e-mails first (hr before general), at most 4. contact_name/contact_title only if a recruiter/HR person is clearly named on \
the pages. phone = the main company or HR number. Omit anything not clearly the company's own."""


def _ai_select(company: Company, pages: list[Page], emails: dict[str, str], phones: dict[str, str]) -> dict | None:
    if not emails and not phones:
        return None
    text = "\n\n".join(f"[{p.url}]\n{p.text[:1800]}" for p in pages[:4])
    try:
        return AIGateway().complete_json(
            AI_SYSTEM,
            f"COMPANY: {company.name}\nCANDIDATE E-MAILS: {json.dumps(list(emails))}\nCANDIDATE PHONES: {json.dumps(list(phones))}\n\nPAGES:\n{text}",
            max_tokens=700,
        )
    except Exception as exc:  # noqa: BLE001
        logger.bind(company=company.name).warning("employer_ai_select_failed: {}", exc)
        return None


def _assemble(company: Company, website: str, pages: list[Page]) -> EnrichmentResult:
    emails, phones = candidates(pages)
    emails = {e: u for e, u in emails.items() if _belongs(e, website, company.name)}
    result = EnrichmentResult(status="none", website=website, pages=[p.url for p in pages])
    ai = _ai_select(company, pages, emails, phones)

    chosen: list[dict] = []
    if ai:
        for item in (ai.get("emails") or [])[:4]:
            email = _clean_email(str((item or {}).get("email") or ""))
            if email in emails:  # must have been found on the pages
                chosen.append({"email": email, "kind": item.get("kind") if item.get("kind") in ("hr", "general", "other") else _kind(email), "page": emails[email]})
        phone = str(ai.get("phone") or "").strip()
        if phone and phone in phones:
            result.phones = [phone]
        for key in ("contact_name", "contact_title", "address"):
            value = str(ai.get(key) or "").strip()
            if value and value.lower() in " ".join(p.text for p in pages).lower():  # only text the pages really contain
                setattr(result, key, value[:200])
        result.confidence = ai.get("confidence") if ai.get("confidence") in ("high", "medium", "low") else None
    if not chosen:  # AI unavailable or chose nothing usable: rank what was found by the mailbox name
        ranked = sorted(emails, key=lambda e: {"hr": 0, "general": 1, "other": 2}[_kind(e)])
        ranked = [e for e in ranked if _same_site("https://" + e.split("@")[1], website)] or ranked
        chosen = [{"email": e, "kind": _kind(e), "page": emails[e]} for e in ranked[:3] if _kind(e) != "other"]
        result.confidence = result.confidence or "low"
    if not result.phones and phones:
        result.phones = [next(iter(phones))] if not ai else []
    result.emails = chosen
    result.status = "found" if (chosen or result.phones or result.contact_name) else "none"
    if result.status == "none":
        result.note = "The website was read but no contact e-mail or phone is published on it."
    return result


# ------------------------------------------------------------------ entry points
def enrich_company(db: Session, company: Company, job: Job | None = None) -> EnrichmentResult:
    """Runs the whole lookup for one employer and stores the result on the company (never touching hand-entered fields)."""
    fetcher = _Fetcher()
    try:
        website, home = resolve_website(fetcher, company, job)
        if website is None or home is None:
            result = EnrichmentResult(status="failed", note="The employer's own website could not be found or opened.")
        else:
            result = _assemble(company, website, crawl(fetcher, home))
    except Exception as exc:  # noqa: BLE001 - recorded, never raised into the nightly batch
        logger.bind(company_id=company.id).error("employer_enrichment_failed: {}", exc)
        result = EnrichmentResult(status="failed", note="The lookup hit an error and will be retried later.")
    finally:
        fetcher.close()
    company.enrichment = result.to_json()
    company.enrichment_status = result.status
    company.enriched_at = datetime.now(timezone.utc).isoformat()
    if result.website and not company.website:
        company.website = result.website  # first time we learn the site; a typed-in website is never replaced
    db.commit()
    return result


def needs_enrichment(company: Company) -> bool:
    if not company.enriched_at:
        return True
    age = datetime.now(timezone.utc) - datetime.fromisoformat(company.enriched_at)
    return age.days >= (RETRY_FAILED_AFTER_DAYS if company.enrichment_status == "failed" else STALE_AFTER_DAYS)


def enrich_program_companies(db: Session, program_id: int, limit: int = 20) -> int:
    """After a finder run: look up employers (of this programme's live openings) that have not been enriched recently."""
    done = 0
    seen: set[int] = set()
    from app.services.employer_capture import capture_for_job

    for job in db.query(Job).filter(Job.program_id == program_id, Job.is_active.is_(True)).all():
        companies = [job.company] if job.company is not None else capture_for_job(db, job)
        for company in companies:
            if company is None or company.id in seen or not needs_enrichment(company):
                continue
            seen.add(company.id)
            enrich_company(db, company, job if job.company is not None else None)
            done += 1
            if done >= limit:
                return done
    db.commit()
    return done
