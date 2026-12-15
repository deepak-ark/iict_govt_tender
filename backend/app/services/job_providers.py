"""Live job-search providers for the AI Job Finder.

Only providers that publish a licensed search API are used. LinkedIn, Naukri and Indeed have no public search API for
this purpose and forbid scraping in their terms, so they are deliberately NOT queried here: openings on those portals
reach the TPO as a search link (see opportunity_ai.py) or through a job-source URL the institute is allowed to read.

A provider is "configured" when its key is in the environment; with none configured the finder uses the AI fallback.
"""
import hashlib
from dataclasses import dataclass
from urllib.parse import quote_plus

import httpx

from app.core.config import settings
from app.core.logging import logger

TIMEOUT = 20
PER_TARGET = 8


@dataclass
class RawOpening:
    provider: str
    external_id: str
    title: str
    company: str
    location: str | None
    description: str
    url: str
    posted_at: str | None = None
    salary_min: float | None = None
    salary_max: float | None = None
    employment_type: str | None = None  # full_time | internship | contract
    attribution: str | None = None

    def hash(self, program_id: int) -> str:
        return hashlib.sha256(f"live|{self.provider}|{self.external_id or self.url}|{program_id}".encode()).hexdigest()


def _employment(*hints: str | None) -> str | None:
    text = " ".join(h for h in hints if h).lower()
    if "intern" in text:
        return "internship"
    if "contract" in text or "freelance" in text:
        return "contract"
    if "full" in text or "permanent" in text:
        return "full_time"
    return None


def configured_providers() -> list[str]:
    names = []
    if settings.ADZUNA_APP_ID and settings.ADZUNA_APP_KEY:
        names.append("adzuna")
    if settings.JOOBLE_API_KEY:
        names.append("jooble")
    return names


def search_adzuna(role: str, location: str = "India") -> list[RawOpening]:
    """Adzuna publishes a search API with an `in` (India) endpoint. https://developer.adzuna.com/"""
    response = httpx.get(
        "https://api.adzuna.com/v1/api/jobs/in/search/1",
        params={
            "app_id": settings.ADZUNA_APP_ID, "app_key": settings.ADZUNA_APP_KEY, "what": role,
            "results_per_page": PER_TARGET, "content-type": "application/json", "sort_by": "date",
        },
        timeout=TIMEOUT,
    )
    response.raise_for_status()
    out = []
    for item in response.json().get("results", []):
        out.append(RawOpening(
            provider="adzuna", external_id=str(item.get("id") or ""), title=str(item.get("title") or "").strip(),
            company=str((item.get("company") or {}).get("display_name") or "Unknown").strip(),
            location=(item.get("location") or {}).get("display_name"), description=str(item.get("description") or ""),
            url=str(item.get("redirect_url") or ""), posted_at=item.get("created"),
            salary_min=item.get("salary_min"), salary_max=item.get("salary_max"),
            employment_type=_employment(item.get("contract_time"), item.get("contract_type"), item.get("title")),
            attribution="Jobs by Adzuna",
        ))
    return out


def search_jooble(role: str, location: str = "India") -> list[RawOpening]:
    """Jooble's partner API: POST https://jooble.org/api/{key}. https://jooble.org/api/about"""
    response = httpx.post(
        f"https://jooble.org/api/{settings.JOOBLE_API_KEY}", json={"keywords": role, "location": location, "page": 1},
        timeout=TIMEOUT,
    )
    response.raise_for_status()
    out = []
    for item in response.json().get("jobs", [])[:PER_TARGET]:
        out.append(RawOpening(
            provider="jooble", external_id=str(item.get("id") or ""), title=str(item.get("title") or "").strip(),
            company=str(item.get("company") or "Unknown").strip(), location=item.get("location"),
            description=str(item.get("snippet") or ""), url=str(item.get("link") or ""), posted_at=item.get("updated"),
            employment_type=_employment(item.get("type"), item.get("title")), attribution="Jobs by Jooble",
        ))
    return out


SEARCHERS = {"adzuna": search_adzuna, "jooble": search_jooble}


def search_role(role: str, providers: list[str] | None = None) -> tuple[list[RawOpening], list[str]]:
    """Searches every configured provider for one job target. Returns (openings, error messages)."""
    openings: list[RawOpening] = []
    errors: list[str] = []
    for name in providers if providers is not None else configured_providers():
        try:
            openings.extend(o for o in SEARCHERS[name](role) if o.title and o.url)
        except (httpx.HTTPError, ValueError) as exc:
            logger.bind(provider=name, role=role).warning("job_provider_failed: {}", exc)
            errors.append(f"{name}: {exc}")
    return openings, errors


def portal_search_links(role: str) -> dict[str, str]:
    """Search pages on the big portals for a role - opened by the TPO themselves (we never fetch or automate these)."""
    q = quote_plus(role)
    return {
        "LinkedIn": f"https://www.linkedin.com/jobs/search/?keywords={q}&location=India",
        "Naukri": f"https://www.naukri.com/{role.strip().lower().replace(' ', '-')}-jobs",
        "Indeed": f"https://in.indeed.com/jobs?q={q}&l=India",
    }
