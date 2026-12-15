from __future__ import annotations

import enum

from sqlalchemy import Boolean, Enum, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin


class ProgramStatus(str, enum.Enum):
    DRAFT = "draft"
    PUBLISHED = "published"
    UNPUBLISHED = "unpublished"
    ARCHIVED = "archived"


class SkillCategory(str, enum.Enum):
    TECHNICAL = "technical"
    SOFTWARE = "software"
    CREATIVE = "creative"
    SOFT_SKILL = "soft_skill"
    INDUSTRY = "industry"
    DOMAIN = "domain"


class LinkType(str, enum.Enum):
    LINKEDIN = "linkedin"
    PORTFOLIO = "portfolio"
    GITHUB = "github"
    YOUTUBE = "youtube"
    ARTSTATION = "artstation"
    BEHANCE = "behance"


class Program(Base, TimestampMixin):
    __tablename__ = "programs"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    duration_label: Mapped[str | None] = mapped_column(String(60))
    status: Mapped[ProgramStatus] = mapped_column(Enum(ProgramStatus), default=ProgramStatus.DRAFT, nullable=False)
    tagline: Mapped[str | None] = mapped_column(String(200))          # e.g. "From Imagination to Interactive Reality…"
    short_description: Mapped[str | None] = mapped_column(String(300))  # shown on listing cards
    description: Mapped[str | None] = mapped_column(Text)              # full detail-page copy
    cover_image_asset_id: Mapped[int | None] = mapped_column(ForeignKey("file_assets.id"), nullable=True)

    # Programme-level links entered when the programme is created. They
    # pre-fill the matching fields on a student's Contact & Professional
    # Links step when that programme is selected.
    github_url: Mapped[str | None] = mapped_column(String(300))
    youtube_url: Mapped[str | None] = mapped_column(String(300))
    artstation_url: Mapped[str | None] = mapped_column(String(300))
    behance_url: Mapped[str | None] = mapped_column(String(300))

    cover_image: Mapped["FileAsset | None"] = relationship()  # noqa: F821
    skills: Mapped[list["ProgramSkill"]] = relationship(back_populates="program", cascade="all, delete-orphan")
    required_links: Mapped[list["ProgramRequiredLink"]] = relationship(
        back_populates="program", cascade="all, delete-orphan"
    )
    projects: Mapped[list["ProgramProject"]] = relationship(back_populates="program", cascade="all, delete-orphan")
    careers: Mapped[list["ProgramCareer"]] = relationship(back_populates="program", cascade="all, delete-orphan")
    declaration_lines: Mapped[list["ProgramDeclarationLine"]] = relationship(
        back_populates="program", cascade="all, delete-orphan"
    )
    objectives: Mapped[list["ProgramObjective"]] = relationship(back_populates="program", cascade="all, delete-orphan")
    features: Mapped[list["ProgramFeature"]] = relationship(back_populates="program", cascade="all, delete-orphan")
    usps: Mapped[list["ProgramUSP"]] = relationship(back_populates="program", cascade="all, delete-orphan")
    enrollment_steps: Mapped[list["ProgramEnrollmentStep"]] = relationship(
        back_populates="program", cascade="all, delete-orphan"
    )
    opportunity_categories: Mapped[list["ProgramOpportunityCategory"]] = relationship(
        back_populates="program", cascade="all, delete-orphan"
    )

    @property
    def cover_image_url(self) -> str | None:
        # A plain Python property (not a mapped column) — Pydantic's
        # from_attributes reads it exactly like any other attribute, so
        # ProgramOut picks it up with zero extra wiring on the schema side.
        return f"/media/{self.cover_image.storage_path}" if self.cover_image else None


class Skill(Base, TimestampMixin):
    __tablename__ = "skills"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    code: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    category: Mapped[SkillCategory] = mapped_column(Enum(SkillCategory), nullable=False)
    description: Mapped[str | None] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class ProgramSkill(Base):
    __tablename__ = "program_skills"
    __table_args__ = (UniqueConstraint("program_id", "skill_id", name="uq_program_skill"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    program_id: Mapped[int] = mapped_column(ForeignKey("programs.id", ondelete="CASCADE"), nullable=False)
    skill_id: Mapped[int] = mapped_column(ForeignKey("skills.id", ondelete="CASCADE"), nullable=False)
    is_suggested: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)  # curated by curriculum head

    program: Mapped["Program"] = relationship(back_populates="skills")
    skill: Mapped["Skill"] = relationship()


class ProgramRequiredLink(Base):
    """Which output links are compulsory for a given program.
    LinkedIn + Portfolio are compulsory for every program by convention;
    the third slot (GitHub / YouTube / ArtStation / Behance) varies per program."""
    __tablename__ = "program_required_links"
    __table_args__ = (UniqueConstraint("program_id", "link_type", name="uq_program_link"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    program_id: Mapped[int] = mapped_column(ForeignKey("programs.id", ondelete="CASCADE"), nullable=False)
    link_type: Mapped[LinkType] = mapped_column(Enum(LinkType), nullable=False)
    is_required: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    program: Mapped["Program"] = relationship(back_populates="required_links")


class ProgramProject(Base, TimestampMixin):
    """Curriculum-fixed project a student in this program may pick for their profile.
    Students attach their own link/description; they don't invent the project name."""
    __tablename__ = "program_projects"

    id: Mapped[int] = mapped_column(primary_key=True)
    program_id: Mapped[int] = mapped_column(ForeignKey("programs.id", ondelete="CASCADE"), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    default_tools: Mapped[str | None] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    program: Mapped["Program"] = relationship(back_populates="projects")


class ProgramCareer(Base):
    """Target job role suggestions a student picks 1-3 from, in priority order."""
    __tablename__ = "program_careers"

    id: Mapped[int] = mapped_column(primary_key=True)
    program_id: Mapped[int] = mapped_column(ForeignKey("programs.id", ondelete="CASCADE"), nullable=False)
    role_title: Mapped[str] = mapped_column(String(150), nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    program: Mapped["Program"] = relationship(back_populates="careers")


class ProgramDeclarationLine(Base):
    __tablename__ = "program_declaration_lines"

    id: Mapped[int] = mapped_column(primary_key=True)
    # NULL = the generic Student Declaration shown to every student, whatever their program. (A line tied to a
    # program id is legacy data and is no longer used.)
    program_id: Mapped[int | None] = mapped_column(ForeignKey("programs.id", ondelete="CASCADE"), nullable=True)
    text: Mapped[str] = mapped_column(String(500), nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    program: Mapped["Program | None"] = relationship(back_populates="declaration_lines")


# ---- Program detail-page content: five point-list sections, each editable
# with its own dynamic add/remove, matching the marketing-style program page
# (Objectives / Key Course Features / Why Choose Us / Enrollment Process /
# Career Opportunities) rather than the plain flat `description` field. ----

class ProgramObjective(Base):
    __tablename__ = "program_objectives"

    id: Mapped[int] = mapped_column(primary_key=True)
    program_id: Mapped[int] = mapped_column(ForeignKey("programs.id", ondelete="CASCADE"), nullable=False)
    text: Mapped[str] = mapped_column(String(400), nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    program: Mapped["Program"] = relationship(back_populates="objectives")


class ProgramFeature(Base):
    """'Key Course Features' bullet points (e.g. named specializations)."""
    __tablename__ = "program_features"

    id: Mapped[int] = mapped_column(primary_key=True)
    program_id: Mapped[int] = mapped_column(ForeignKey("programs.id", ondelete="CASCADE"), nullable=False)
    text: Mapped[str] = mapped_column(String(400), nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    program: Mapped["Program"] = relationship(back_populates="features")


class ProgramUSP(Base):
    """'Why Choose Us?' bullet points."""
    __tablename__ = "program_usps"

    id: Mapped[int] = mapped_column(primary_key=True)
    program_id: Mapped[int] = mapped_column(ForeignKey("programs.id", ondelete="CASCADE"), nullable=False)
    text: Mapped[str] = mapped_column(String(400), nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    program: Mapped["Program"] = relationship(back_populates="usps")


class ProgramEnrollmentStep(Base):
    """'Enrollment Process' steps, e.g. "Application: Submit your…"."""
    __tablename__ = "program_enrollment_steps"

    id: Mapped[int] = mapped_column(primary_key=True)
    program_id: Mapped[int] = mapped_column(ForeignKey("programs.id", ondelete="CASCADE"), nullable=False)
    text: Mapped[str] = mapped_column(String(400), nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    program: Mapped["Program"] = relationship(back_populates="enrollment_steps")


class ProgramOpportunityCategory(Base):
    """A career-opportunities grouping, e.g. "Art & Asset Creation" —
    holds its own dynamically-added list of role bullet points."""
    __tablename__ = "program_opportunity_categories"

    id: Mapped[int] = mapped_column(primary_key=True)
    program_id: Mapped[int] = mapped_column(ForeignKey("programs.id", ondelete="CASCADE"), nullable=False)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    program: Mapped["Program"] = relationship(back_populates="opportunity_categories")
    roles: Mapped[list["ProgramOpportunityRole"]] = relationship(
        back_populates="category", cascade="all, delete-orphan"
    )


class ProgramOpportunityRole(Base):
    __tablename__ = "program_opportunity_roles"

    id: Mapped[int] = mapped_column(primary_key=True)
    category_id: Mapped[int] = mapped_column(
        ForeignKey("program_opportunity_categories.id", ondelete="CASCADE"), nullable=False
    )
    text: Mapped[str] = mapped_column(String(400), nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    category: Mapped["ProgramOpportunityCategory"] = relationship(back_populates="roles")
