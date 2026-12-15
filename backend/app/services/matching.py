"""Hybrid job matching: deterministic skill/preference overlap (weighted,
explainable) blended with an optional AI semantic score. Never AI-only —
non-negotiable #12 in the architecture brief.

Weights: required skills 40% / preferred skills 20% / program-career match 15%
/ experience 10% / location 10% / other 5%.
"""
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.models.placement import Job, JobSkill
from app.models.student import PlacementPreference, StudentProfile, StudentSkill
from app.services.career_roles import available_roles_for, selected_roles_for

W_REQUIRED = 0.40
W_PREFERRED = 0.20
W_PROGRAM_CAREER = 0.15
W_EXPERIENCE = 0.10
W_LOCATION = 0.10
W_OTHER = 0.05


def skills_match(a: str, b: str) -> bool:
    """Same skill despite wording: 'Maya' vs 'Autodesk Maya', 'Unreal' vs 'Unreal Engine 5'."""
    a, b = a.strip().lower(), b.strip().lower()
    if not a or not b:
        return False
    if a == b:
        return True
    shorter, longer = sorted((a, b), key=len)
    return len(shorter) >= 3 and (f" {shorter} " in f" {longer} ")


def _held(student_skills: set[str], wanted: list[str]) -> list[str]:
    return [w for w in wanted if any(skills_match(s, w) for s in student_skills)]


@dataclass
class MatchBreakdown:
    required_skill_score: float
    preferred_skill_score: float
    program_career_score: float
    experience_score: float
    location_score: float
    final_score: float
    matched_skills: list[str] | None = None
    missing_skills: list[str] | None = None
    role_priority: int | None = None


def _student_skill_names(db: Session, student_id: int) -> set[str]:
    rows = db.query(StudentSkill).filter(StudentSkill.student_id == student_id).all()
    names = set()
    for row in rows:
        if row.skill is not None:
            names.add(row.skill.name.strip().lower())
        elif row.custom_name:
            names.add(row.custom_name.strip().lower())
    return names


def compute_match(db: Session, *, student: StudentProfile, job: Job) -> MatchBreakdown:
    student_skills = _student_skill_names(db, student.id)

    job_skills = db.query(JobSkill).filter(JobSkill.job_id == job.id).all()
    required = [js.skill_name_raw.strip().lower() for js in job_skills if js.is_required]
    preferred = [js.skill_name_raw.strip().lower() for js in job_skills if not js.is_required]

    held_required = _held(student_skills, required)
    held_preferred = _held(student_skills, preferred)
    required_score = len(held_required) / len(required) if required else 1.0
    preferred_score = len(held_preferred) / len(preferred) if preferred else 1.0
    display = {js.skill_name_raw.strip().lower(): js.skill_name_raw.strip() for js in job_skills}

    # Roles come from the programme's Career Opportunities. If the student
    # prioritised some, only those count and earlier picks score higher;
    # if not, any of the programme's roles is a full match.
    program_career_score = 0.0
    pref: PlacementPreference | None = student.placement_preference
    job_title = job.job_title.strip().lower()
    suggested = (job.suggested_role or "").strip().lower()
    picks = selected_roles_for(student)
    role_priority = None
    for i, role in enumerate(picks or available_roles_for(student)):
        role = role.strip().lower()
        if (suggested and suggested == role) or role in job_title or job_title in role:
            program_career_score = 1.0 - (i * 0.2) if picks else 1.0
            role_priority = i + 1 if picks else None
            break

    experience_score = 0.5  # neutral default when either side is unspecified
    if job.experience_required and student.professional_profile and student.professional_profile.total_experience_years is not None:
        # Very light heuristic: fresher-friendly postings score high for freshers, etc.
        req = job.experience_required.lower()
        years = student.professional_profile.total_experience_years
        if "fresher" in req or "0" in req:
            experience_score = 1.0 if years < 1 else 0.6
        else:
            experience_score = 1.0 if years >= 1 else 0.4

    location_score = 0.5
    if pref and pref.preferred_locations and job.location:
        wanted = {loc.strip().lower() for loc in pref.preferred_locations.split(",")}
        location_score = 1.0 if job.location.strip().lower() in wanted else 0.3

    final = (
        required_score * W_REQUIRED
        + preferred_score * W_PREFERRED
        + program_career_score * W_PROGRAM_CAREER
        + experience_score * W_EXPERIENCE
        + location_score * W_LOCATION
        + 0.5 * W_OTHER  # "other" factors reserved for future signals
    )

    return MatchBreakdown(
        required_skill_score=round(required_score, 3),
        preferred_skill_score=round(preferred_score, 3),
        program_career_score=round(program_career_score, 3),
        experience_score=round(experience_score, 3),
        location_score=round(location_score, 3),
        final_score=round(final, 3),
        matched_skills=[display[w] for w in held_required + held_preferred],
        missing_skills=[display[w] for w in required if w not in held_required],
        role_priority=role_priority,
    )
