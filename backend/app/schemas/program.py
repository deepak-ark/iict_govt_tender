from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.program import LinkType, ProgramStatus, SkillCategory


class SkillOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    code: str
    category: SkillCategory


class SkillCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    code: str = Field(min_length=1, max_length=120)
    category: SkillCategory
    description: str | None = None


class ProgramRequiredLinkOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    link_type: LinkType
    is_required: bool


class ProgramRequiredLinkSet(BaseModel):
    link_type: LinkType
    is_required: bool = True


class ProgramCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    code: str = Field(min_length=1, max_length=40)
    duration_label: str | None = None
    tagline: str | None = Field(None, max_length=200)
    short_description: str | None = Field(None, max_length=300)
    description: str | None = None
    github_url: str | None = Field(None, max_length=300)
    youtube_url: str | None = Field(None, max_length=300)
    artstation_url: str | None = Field(None, max_length=300)
    behance_url: str | None = Field(None, max_length=300)

    @field_validator("github_url", "youtube_url", "artstation_url", "behance_url", mode="before")
    @classmethod
    def _blank_link_to_none(cls, value):
        # An emptied text box arrives as "" — store it as "no link".
        return value.strip() or None if isinstance(value, str) else value
    skill_ids: list[int] = []
    required_links: list[ProgramRequiredLinkSet] = []
    # Soft skills suggested to this programme's students (Professional & Soft Skills step).
    soft_skills: list[str] | None = None


class ProgramUpdate(BaseModel):
    soft_skills: list[str] | None = None  # None = leave as is; a list replaces the suggestions
    name: str | None = Field(None, min_length=1, max_length=200)
    duration_label: str | None = None
    tagline: str | None = Field(None, max_length=200)
    short_description: str | None = Field(None, max_length=300)
    description: str | None = None
    github_url: str | None = Field(None, max_length=300)
    youtube_url: str | None = Field(None, max_length=300)
    artstation_url: str | None = Field(None, max_length=300)
    behance_url: str | None = Field(None, max_length=300)
    # None = leave as is; a list sets is_required for each link type named in it (others are untouched).
    required_links: list[ProgramRequiredLinkSet] | None = None

    @field_validator("github_url", "youtube_url", "artstation_url", "behance_url", mode="before")
    @classmethod
    def _blank_link_to_none(cls, value):
        # An emptied text box arrives as "" — store it as "no link".
        return value.strip() or None if isinstance(value, str) else value


class PointOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    text: str
    sort_order: int


class PointCreate(BaseModel):
    text: str = Field(min_length=1, max_length=400)


class OpportunityRoleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    text: str
    sort_order: int


class OpportunityRoleCreate(BaseModel):
    text: str = Field(min_length=1, max_length=400)


class OpportunityCategoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    sort_order: int
    roles: list[OpportunityRoleOut] = []


class OpportunityCategoryCreate(BaseModel):
    name: str = Field(min_length=1, max_length=150)


class ProgramOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    code: str
    duration_label: str | None
    status: ProgramStatus
    tagline: str | None
    short_description: str | None
    description: str | None
    github_url: str | None = None
    youtube_url: str | None = None
    artstation_url: str | None = None
    behance_url: str | None = None
    cover_image_url: str | None = None
    # Program -> Batch -> Students: how many batches this programme has, and how many students sit in them.
    batch_count: int = 0
    student_count: int = 0
    skills: list[SkillOut] = []
    required_links: list[ProgramRequiredLinkOut] = []
    objectives: list[PointOut] = []
    features: list[PointOut] = []
    usps: list[PointOut] = []
    enrollment_steps: list[PointOut] = []
    opportunity_categories: list[OpportunityCategoryOut] = []

    @field_validator("skills", mode="before")
    @classmethod
    def _unwrap_program_skills(cls, value):
        # `Program.skills` is a list of the ProgramSkill association object
        # (it carries is_suggested); unwrap to the underlying Skill for the API.
        return [item.skill if hasattr(item, "skill") else item for item in value]


class ProgramProjectOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    title: str
    default_tools: str | None


class ProgramProjectCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    default_tools: str | None = None


class DeclarationLineOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    text: str
    sort_order: int
