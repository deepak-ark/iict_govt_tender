"""Generate an editable resume summary from the skills the student's selected job targets require."""
import json
import re

from sqlalchemy.orm import Session

from app.core.exceptions import AIProviderError
from app.models.student import MAX_SUMMARY_CHARS, StudentProfile
from app.services.ai.gateway import AIGateway
from app.services.summary_samples import SINGLE_PROMPT, target_facts


def generate_professional_summary(db: Session, profile: StudentProfile, job_targets: list[str]) -> str:
    if not job_targets:
        raise ValueError("Pick your job targets first - the summary is written for the job targets you select.")
    facts = target_facts(db, profile, job_targets)
    result = AIGateway().complete_json(SINGLE_PROMPT, "CANDIDATE_DATA:\n" + json.dumps(facts, ensure_ascii=False), max_tokens=700)
    summary = re.sub(r"\s+", " ", str(result.get("summary") or "")).strip()
    if not summary:
        raise AIProviderError("The AI provider returned an empty professional summary.")
    if len(summary) > MAX_SUMMARY_CHARS:
        shortened = summary[: MAX_SUMMARY_CHARS - 1].rsplit(" ", 1)[0].rstrip(" ,;:-")
        summary = shortened + "."
    return summary
