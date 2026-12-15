"""Education tender search runs: Claude AI -> OpenAI -> web search, de-duplicated, graded by potential, stored and
e-mailed to the addresses in tender_email_recipients."""
from __future__ import annotations

from sqlalchemy import Boolean, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin


class TenderSearchRun(Base, TimestampMixin):
    """One keyword search. It runs in the background; the page polls it until status is no longer 'running'."""
    __tablename__ = "tender_search_runs"

    id: Mapped[int] = mapped_column(primary_key=True)
    keyword: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    triggered_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    # running | success | partial (a source failed but others worked) | failed
    status: Mapped[str] = mapped_column(String(20), default="running", nullable=False)
    # what it is doing right now: claude | openai | web | dedupe | categorise | email | done
    stage: Mapped[str] = mapped_column(String(20), default="claude", nullable=False)
    # JSON: {"claude": {"status": "ok|failed|skipped|pending", "count": 12, "error": null}, "openai": {...}, "web": {...}}
    source_status: Mapped[str | None] = mapped_column(Text)
    total_found: Mapped[int] = mapped_column(Integer, default=0, nullable=False)  # before de-duplication
    duplicates_removed: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    high_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    medium_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    low_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    # pending | sent | partial | failed | skipped (no recipients / nothing found)
    email_status: Mapped[str] = mapped_column(String(20), default="pending", nullable=False)
    email_sent_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    email_error: Mapped[str | None] = mapped_column(Text)
    error_message: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[str] = mapped_column(String(40), nullable=False)
    finished_at: Mapped[str | None] = mapped_column(String(40))

    results: Mapped[list["TenderSearchResult"]] = relationship(
        back_populates="run", cascade="all, delete-orphan", order_by="TenderSearchResult.rank"
    )


class TenderSearchResult(Base, TimestampMixin):
    """One de-duplicated tender in a run's final listing."""
    __tablename__ = "tender_search_results"

    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("tender_search_runs.id", ondelete="CASCADE"), nullable=False, index=True)
    rank: Mapped[int] = mapped_column(Integer, default=0, nullable=False)  # order inside the run (high first)
    potential: Mapped[str] = mapped_column(String(10), nullable=False, index=True)  # high | medium | low
    potential_reason: Mapped[str | None] = mapped_column(String(500))
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    url: Mapped[str] = mapped_column(String(1000), nullable=False)
    snippet: Mapped[str | None] = mapped_column(Text)
    source: Mapped[str | None] = mapped_column(String(255))  # site the link is on
    found_by: Mapped[str] = mapped_column(String(60), nullable=False)  # e.g. "claude,openai,web"
    organization: Mapped[str | None] = mapped_column(String(300))
    location: Mapped[str | None] = mapped_column(String(255))
    published_at: Mapped[str | None] = mapped_column(String(40))
    closing_date: Mapped[str | None] = mapped_column(String(20))
    value: Mapped[str | None] = mapped_column(String(120))
    reference_no: Mapped[str | None] = mapped_column(String(120))
    status: Mapped[str] = mapped_column(String(20), default="unknown", nullable=False)  # open | closed | unknown
    kind: Mapped[str] = mapped_column(String(10), default="web", nullable=False)  # ai | web | news
    tender_site: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    education_match: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    run: Mapped[TenderSearchRun] = relationship(back_populates="results")


class TenderEmailRecipient(Base, TimestampMixin):
    """Addresses that receive every tender listing by e-mail."""
    __tablename__ = "tender_email_recipients"

    id: Mapped[int] = mapped_column(primary_key=True)
    # 190 chars: a utf8mb4 unique index must stay under 1000 bytes on MyISAM (190 x 4 = 760)
    email: Mapped[str] = mapped_column(String(190), unique=True, nullable=False)
    name: Mapped[str | None] = mapped_column(String(120))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    # "to" or "cc": the listing goes out as one e-mail with the "to" addresses in To and the "cc" addresses in Cc
    send_as: Mapped[str] = mapped_column(String(2), default="to", server_default="to", nullable=False)
