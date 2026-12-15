from pydantic import BaseModel, ConfigDict

from app.core.time import ISTDateTime
from app.models.student import GeneratedResumeKind


class ResumeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    original_filename: str
    template_code: str
    created_at: ISTDateTime | None = None  # serialised with an explicit +05:30 offset


class ResumeUploadResponse(BaseModel):
    resume_id: int
    extraction_status: str = "queued"
    celery_task_id: str | None = None


class ResumeTemplateOut(BaseModel):
    code: str
    name: str
    description: str


class GenerateResumeRequest(BaseModel):
    template_code: str


class GeneratedResumeOut(BaseModel):
    id: int
    kind: GeneratedResumeKind
    template_code: str
    created_at: ISTDateTime | None = None
    download_url: str | None = None  # always set — authenticated download for either kind
    public_url: str | None = None    # kind == website only
    preview_url: str | None = None   # kind == pdf with an HTML snapshot: the on-screen version of the same resume
