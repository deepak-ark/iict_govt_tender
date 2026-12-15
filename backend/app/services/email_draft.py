"""AI-written e-mail for sharing students' resumes with an employer, tailored to the job target the students are put
forward for. The model only gets facts from our own records (job, employer, programme, the students' skills) and is told
not to add anything else; the sender's contact line and the candidate list are appended by the caller."""
import json
import re
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.core.logging import logger
from app.models.placement import Company, Job
from app.models.program import Program
from app.models.student import SkillKind, StudentProfile
from app.services.ai.gateway import AIGateway
from app.services.matching import compute_match

SYSTEM_PROMPT = """You write the covering e-mail a college placement officer sends to an employer when forwarding students' \
resumes. The sender is the Training & Placement team of the Indian Institute of Creative Technologies (IICT), which trains \
students in animation, VFX, game design, XR and related creative-tech fields. Write for the JOB TARGET given - the role the students are being proposed for; mention the vacancy title (job_title) only as the reference for the opening. Explain, in \
plain words, why students from this programme suit that role, using only the facts supplied. "skills_the_job_asks_for" is \
what the EMPLOYER wants: never say the programme teaches or covers those skills, and only say students have a skill if it \
appears in "students_skills" (you may refer to the role's needs generally). Do not describe the programme's curriculum beyond \
its name. Rules: warm, professional, concise, 110-160 words; plain text, no markdown, no \
bullet lists; start with a greeting (use the contact person's name if given, otherwise "Dear Hiring Team,"); say the resumes \
are attached; invite the employer to reply to arrange interviews. Do NOT list candidate names or details (a candidate list \
and the sender's signature are added automatically), do NOT sign off, do NOT invent facts, grades, projects, internships or \
promises, and do NOT mention AI. Subject: at most 80 characters, mention the role and IICT. Return ONLY JSON: \
{"subject": str, "body": str}."""


SIGNOFF = re.compile(r"^\s*(warm |kind |best |with )?(regards|sincerely|thanks|thank you|yours (sincerely|faithfully)|best wishes|cheers)[,.!]?\s*$", re.I)


def strip_signoff(body: str) -> str:
    """The sender's name and contact line are appended by the caller, so a closing the model wrote itself is dropped."""
    lines = body.rstrip().split("\n")
    for i in range(len(lines) - 1, max(len(lines) - 5, -1), -1):
        if SIGNOFF.match(lines[i]):
            return "\n".join(lines[:i]).rstrip()
    return body.rstrip()


@dataclass
class EmailDraft:
    subject: str
    body: str
    ai: bool


def _fallback(job: Job, target: str, program: Program, employer_name: str | None, contact_name: str | None, count: int) -> EmailDraft:
    who = "candidate" if count == 1 else "candidates"
    greeting = f"Dear {contact_name}," if contact_name else "Dear Hiring Team,"
    company = f" at {employer_name}" if employer_name else ""
    return EmailDraft(
        subject=f"IICT {target} candidates for {job.job_title}"[:100],
        body=(
            f"{greeting}\n\nI am writing from the Training & Placement team of the Indian Institute of Creative Technologies (IICT) "
            f"about the {job.job_title} opening{company}. We would like to put forward {count or 'a few'} {who} from our "
            f"{program.name} programme for the {target} role. Their resumes are attached for your review.\n\n"
            "We would be glad to arrange interviews at your convenience; please reply to this e-mail and we will coordinate."
        ),
        ai=False,
    )


def draft_share_email(
    db: Session, *, job: Job, target: str, program: Program, students: list[StudentProfile],
    employer: Company | None = None, contact_name: str | None = None,
) -> EmailDraft:
    employer_name = employer.name if employer else job.company_name
    people = []
    for s in students[:8]:
        match = compute_match(db, student=s, job=job)
        software = [k.skill.name if k.skill is not None else (k.custom_name or "") for k in s.skills if k.kind == SkillKind.SOFTWARE]
        people.append({"skills": [x for x in software if x][:6], "matches_job_skills": (match.matched_skills or [])[:5]})
    facts = {
        "job_target": target, "job_title": job.job_title, "employer": employer_name, "contact_person": contact_name,
        "location": job.location, "employment_type": job.employment_type.value if job.employment_type else None,
        "experience_asked": job.experience_required, "programme": program.name,
        "skills_the_job_asks_for": job.required_skills[:8], "number_of_students": len(students), "students_skills": people,
    }
    try:
        data = AIGateway().complete_json(SYSTEM_PROMPT, "FACTS:\n" + json.dumps(facts, ensure_ascii=False), max_tokens=500)
        subject, body = str(data.get("subject") or "").strip(), str(data.get("body") or "").strip()
        if subject and len(body) > 60:
            return EmailDraft(subject=subject[:120], body=strip_signoff(body)[:3500], ai=True)
    except Exception as exc:  # noqa: BLE001 - never block sharing because the AI is unavailable
        logger.warning("share_email_draft_failed: {}", exc)
    return _fallback(job, target, program, employer_name, contact_name, len(students))
