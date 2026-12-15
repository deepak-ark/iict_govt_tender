"""Renders a student's profile into an ATS-friendly one-page resume (PDF)
or a standalone one-page resume website (HTML) — the two deliverables from
the "generate resume" spec. Both share the exact same Jinja2 markup and the
exact same data context; only the CSS theme (per template_code) and the
output step (PDF vs plain HTML) differ, so the two never drift apart.

The markup deliberately avoids flexbox/grid — xhtml2pdf's renderer only
understands CSS2.1-era layout (floats, inline-block, tables) — which also
happens to be exactly what real ATS parsers cope with best.
"""
import base64
from datetime import date
from io import BytesIO
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape
from pypdf import PdfReader
from xhtml2pdf import pisa

from app.models.program import ProgramProject, Skill
from app.services.resume_extraction import LIMITS, _edu_level, _recency
from app.services.career_roles import available_roles_for, selected_roles_for
from app.services.passing_years import passing_year_allowed
from app.core.time import today_ist
from app.services.file_storage import get_storage
from app.models.student import (
    CV_LATEST_EDUCATION_COUNT, CV_LATEST_EXPERIENCE_COUNT, CV_LATEST_PROJECTS_COUNT, SkillKind, StudentProfile,
)

RESUME_TEMPLATES = [
    {
        "code": "classic-ats",
        "name": "Professional ATS",
        "description": "Centred header with the role you are targeting, bold capitalised sections and the IICT logo - black and white for maximum ATS compatibility.",
    },
    {
        "code": "modern-minimal",
        "name": "Modern Minimal",
        "description": "Left-aligned sans-serif layout with blue headings and the IICT logo - clean and contemporary.",
    },
]

_TEMPLATE_CODES = {t["code"] for t in RESUME_TEMPLATES}

# xhtml2pdf's default (non-embedded) fonts only reliably cover WinAnsi/Latin-1
# — "smart" punctuation students paste in from Word/Google Docs (curly
# quotes, en/em dashes, bullets, ellipses) renders as a missing-glyph box.
# Normalize to plain ASCII equivalents before it ever reaches the template.
_UNICODE_ASCII_MAP = str.maketrans({
    "‘": "'", "’": "'", "“": '"', "”": '"',
    "–": "-", "—": "-", "•": "-", "…": "...", "·": "-",
})


def _clean(text: str | None) -> str | None:
    return text.translate(_UNICODE_ASCII_MAP) if text else text


def _truncate(text: str | None, max_len: int | None) -> str | None:
    if not text or max_len is None or len(text) <= max_len:
        return text
    # Cut at the last space before the limit so a word never gets sliced
    # mid-way — reads as an intentional trim, not a bug.
    cut = text[:max_len].rsplit(" ", 1)[0].rstrip(",.;: ")
    return f"{cut}…"


# Three levels of increasingly aggressive content trimming, tried in order
# until the rendered PDF fits on one page (see render_pdf_single_page) — the
# "one page, mechanically" requirement has to hold even for a 12-year
# veteran's profile with maxed-out descriptions in every field, which no
# fixed set of caps can guarantee on its own.
_TRUNCATION_LEVELS = [
    {"summary": 600, "desc": 1000, "proj_desc": 500, "experience_count": 2, "project_count": 2, "cert_count": None, "award_count": None, "skill_count": None},
    {"summary": 340, "desc": 200, "proj_desc": 180, "experience_count": 2, "project_count": 2, "cert_count": 5, "award_count": 3, "skill_count": 16},
    {"summary": 200, "desc": 110, "proj_desc": 100, "experience_count": 1, "project_count": 1, "cert_count": 3, "award_count": 2, "skill_count": 10},
]

_THEME_CSS = {
    "classic-ats": """
        body { font-family: Times-Roman, Times, serif; font-size: 10pt; color: #111111; line-height: 1.18; }
        h1 { font-size: 20pt; margin: 0 0 3pt; }
        .headline { font-size: 12pt; font-weight: bold; color: #111111; margin: 0 0 3pt; }
        .contact-line { font-size: 9pt; color: #222222; }
        .links-line { font-size: 9pt; }
        .section-title { font-size: 10.5pt; font-weight: bold; color: #111111;
            border-bottom: 1.5pt solid #111111; padding-bottom: 1pt; margin: 6pt 0 3pt; }
        .entry-title { font-weight: bold; }
        .entry-meta { color: #444444; font-size: 9pt; }
        .project-type { font-weight: bold; font-style: italic; color: #111111; }
        .dash-line { color: #222222; }
        a { color: #111111; }
        .seg.on { background-color: #111111; }
    """,
    "modern-minimal": """
        body { font-family: Helvetica, Arial, sans-serif; font-size: 9.5pt; color: #1f2937; line-height: 1.2; }
        h1 { font-size: 21pt; margin: 0 0 2pt; color: #1d4ed8; }
        .headline { font-size: 11pt; font-weight: bold; color: #374151; margin: 0 0 4pt; }
        .contact-line { font-size: 8.75pt; color: #4b5563; }
        .links-line { font-size: 8.75pt; }
        .section-title { font-size: 10pt; font-weight: bold; color: #1d4ed8;
            border-bottom: 1pt solid #93b4f5; padding-bottom: 1pt; margin: 7pt 0 3pt; }
        .entry-title { font-weight: bold; color: #111827; }
        .entry-meta { color: #6b7280; font-size: 8.75pt; }
        .project-type { font-weight: bold; color: #1d4ed8; }
        .dash-line { color: #374151; }
        .chip { background-color: #dbeafe; color: #1d4ed8; }
        a { color: #1d4ed8; }
        .seg.on { background-color: #1d4ed8; }
    """,
}

_TEMPLATES_DIR = Path(__file__).resolve().parent.parent / "templates" / "resume"
INSTITUTE_NAME = "Indian Institute Of Creative Technologies, Mumbai"


def _load_logo() -> str | None:
    """The IICT logo (iict-logo.svg, the same file as the app's assets/images/logo.svg) as a data URI, so it renders in
    the PDF, the on-screen preview and the standalone page alike."""
    path = _TEMPLATES_DIR / "iict-logo.svg"
    return "data:image/svg+xml;base64," + base64.b64encode(path.read_bytes()).decode("ascii") if path.exists() else None


_LOGO = _load_logo()


def _load_favicon() -> str | None:
    """The IICT sunburst mark as a data URI - the tab icon of every generated page (portfolio site, resume preview), so a
    browser never falls back to some other icon for the address."""
    path = _TEMPLATES_DIR / "iict-mark.svg"
    return "data:image/svg+xml;base64," + base64.b64encode(path.read_bytes()).decode("ascii") if path.exists() else None


_FAVICON = _load_favicon()
# The PDF renderer cannot read an SVG from a data URI but draws one from a file path; browsers (the on-screen
# preview and the standalone page) take the data URI.
_LOGO_FILE = (_TEMPLATES_DIR / "iict-logo.svg").as_posix()

_env = Environment(
    loader=FileSystemLoader(str(_TEMPLATES_DIR)),
    autoescape=select_autoescape(["html"]),
)


def resolve_template_code(template_code: str | None) -> str:
    if template_code in _TEMPLATE_CODES:
        return template_code
    return RESUME_TEMPLATES[0]["code"]


# Drawn as 1-4 filled bars next to each soft skill on the CV and portfolio.
_LEVELS = {"beginner": 1, "intermediate": 2, "advanced": 3, "expert": 4}


def _ym(value) -> str | None:
    """A date as 'YYYY-MM' for the CV (strings pass through unchanged)."""
    return value.strftime("%Y-%m") if hasattr(value, "strftime") else value


def _bullets(text: str | None) -> list[str]:
    """A description written one point per line, as a list (leading dashes/bullets dropped)."""
    lines = (line.strip().lstrip("-•*· ").strip() for line in (text or "").splitlines())
    return [line for line in lines if line]


def _target_roles(profile: StudentProfile, limit: int) -> tuple[list[str], bool]:
    """The roles to state on the CV: the student's prioritised picks (first = top
    priority) or, if they haven't picked, their programme's career roles."""
    picks = selected_roles_for(profile)
    roles = picks or available_roles_for(profile)
    return roles[:limit], bool(picks)


def build_resume_context(profile: StudentProfile, level: int = 0, *, web: bool = False) -> dict:
    """`web=True` is for the portfolio site: no one-page trimming and no
    ASCII-fication (browsers render real quotes/dashes fine), so everything
    the student entered is shown."""
    caps = _TRUNCATION_LEVELS[min(level, len(_TRUNCATION_LEVELS) - 1)]
    if web:
        caps = {k: None for k in caps}
        clean, trunc = (lambda text: text), (lambda text, _max: text)
    else:
        clean, trunc = _clean, _truncate

    # Entry order is latest-first (the student adds their latest qualification first).
    education = sorted(profile.education, key=lambda e: e.sort_order)
    projects = sorted(profile.projects, key=lambda p: p.sort_order)  # latest first, like education
    experience = sorted(profile.experience, key=lambda x: (x.start_month or "", x.id), reverse=True)
    if not web:
        education = education[:CV_LATEST_EDUCATION_COUNT]
        projects = projects[:caps["project_count"]]
        experience = experience[:caps["experience_count"]]
    else:
        # The portfolio follows the same limits as the Student Form's resume upload: the 2 highest qualifications and the
        # latest 2 projects / experiences / certifications / awards, so it never shows more than the form allows.
        education = sorted(
            education, key=lambda e: (_edu_level({"qualification": e.qualification}), e.completion_month or ""), reverse=True,
        )[: LIMITS["education"]]
        projects = projects[: LIMITS["projects"]]
        experience = sorted(
            experience,
            key=lambda x: _recency({"end_month": "Present" if x.is_current else x.end_month, "start_month": x.start_month}, ("end_month", "start_month"), True),
            reverse=True,
        )[: LIMITS["experience"]]

    def skill_name(skill_row) -> str:
        return skill_row.skill.name if skill_row.skill else (skill_row.custom_name or "")

    software_skills = [skill_name(s) for s in profile.skills if s.kind == SkillKind.SOFTWARE]
    soft_skills = [(skill_name(s), s.proficiency.value) for s in profile.skills if s.kind == SkillKind.PROFESSIONAL_SOFT]
    if caps["skill_count"] is not None:
        # ~2/3 of the budget to software skills — they carry more ATS-keyword
        # weight than the soft-skill list, so trim that list first/harder.
        software_skills = software_skills[: max(1, round(caps["skill_count"] * 0.65))]
        soft_skills = soft_skills[: max(1, caps["skill_count"] - len(software_skills))]

    target_roles, roles_prioritised = _target_roles(profile, 3 if caps["skill_count"] is not None else 4)

    certifications = profile.certifications[: caps["cert_count"]] if caps["cert_count"] is not None else profile.certifications
    awards = profile.awards[: caps["award_count"]] if caps["award_count"] is not None else profile.awards
    if web:
        # Software & Knowledge Level: at most 5 (the first ones listed), exactly as when a resume is uploaded.
        software_skills = software_skills[: LIMITS["software_skills"]]
        newest = lambda value: (value is not None, value or date.min)  # noqa: E731 - undated entries last
        certifications = sorted(certifications, key=lambda c: newest(c.issue_date), reverse=True)[: LIMITS["certifications"]]
        awards = sorted(awards, key=lambda a: newest(a.award_date), reverse=True)[: LIMITS["awards"]]

    def project_title(p) -> str:
        return p.title_override or (p.program_project.title if p.program_project else "Project")

    photo_path, photo_data = _profile_photo(profile)

    location = ", ".join(part for part in (profile.city, profile.state, profile.country) if part)

    program = profile.program
    batch = profile.batch
    institute_education = None
    if program is not None:
        title = program.name + (f" ({program.duration_label})" if program.duration_label else "")
        detail_parts = []
        if batch is not None:
            detail_parts.append(batch.name if batch.name.lower().startswith("batch") else f"Batch {batch.name}")
            detail_parts.append(f"Batch Year {batch.year}")
        if profile.year_of_passing and passing_year_allowed(profile, profile.year_of_passing):
            month = _MONTH_NAMES[profile.passing_month - 1] + " " if profile.passing_month and 1 <= profile.passing_month <= 12 else ""
            detail_parts.append(f"Year of Passing: {month}{profile.year_of_passing}")
        institute_education = {"title": clean(title), "institute": INSTITUTE_NAME, "detail": " | ".join(detail_parts) or None}
        # The student's own list may already carry this diploma - show it once.
        education = [e for e in education if not (e.qualification and program.name.lower() in e.qualification.lower())]

    return {
        "photo_path": photo_path,
        "photo_data": photo_data,
        "full_name": f"{profile.first_name} {profile.last_name}".strip(),
        "headline": program.name if program else None,
        # Under the name on the CV: the role the student is going for (their top priority), else the programme.
        "title_line": clean(target_roles[0]) if target_roles else (program.name if program else None),
        "institute_education": institute_education,
        "location": location or None,
        "phone": profile.phone,
        "email": profile.professional_email,
        "links": [
            (label, url) for label, url in (
                ("LinkedIn", profile.linkedin_url), ("Portfolio", profile.portfolio_url),
                ("GitHub", profile.github_url), ("YouTube", profile.youtube_url),
                ("ArtStation", profile.artstation_url), ("Behance", profile.behance_url),
            ) if url
        ],
        "summary": trunc(clean(profile.professional_summary), caps["summary"]),
        "target_roles": [clean(r) for r in target_roles],
        "roles_prioritised": roles_prioritised,
        "education": [
            {
                "qualification": clean(e.qualification), "stream": clean(e.stream), "institution": clean(e.institution),
                "university_or_board": clean(e.university_or_board), "completion_month": e.completion_month,
                "grade": e.grade,
            }
            for e in education
        ],
        "software_skills": [clean(s) for s in software_skills],
        "soft_skills": [{"name": clean(name), "level": _LEVELS.get(level, 2), "label": level.title()} for name, level in soft_skills],
        "projects": [
            {
                "title": clean(project_title(p)), "description": trunc(clean(p.description), caps["proj_desc"]),
                "bullets": _bullets(trunc(clean(p.description), caps["proj_desc"])),
                "project_type": clean(p.project_type), "role": clean(p.role),
                "project_url": p.project_url,
                "tools_line": clean(", ".join(filter(None, [p.tools, *(ps.skill.name for ps in p.skills)])) or None),
            }
            for p in projects
        ],
        "experience": [
            {
                "title": clean(x.title), "organization": clean(x.organization),
                "employment_type": x.employment_type.replace("_", " ").title() if x.employment_type else None,
                "start_month": x.start_month, "end_month": x.end_month, "is_current": x.is_current,
                "description": trunc(clean(x.description), caps["desc"]),
                "bullets": _bullets(trunc(clean(x.description), caps["desc"])),
            }
            for x in experience
        ],
        "certifications": [
            {
                "name": clean(c.name), "issuing_organization": clean(c.issuing_organization), "issue_date": _ym(c.issue_date),
                "credential_id": clean(c.credential_id), "credential_url": c.credential_url,
            }
            for c in certifications
        ],
        "awards": [
            {"title": clean(a.title), "issuer": clean(a.issuer), "award_date": _ym(a.award_date), "description": clean(a.description)}
            for a in awards
        ],
    }


_SAMPLE_CONTEXT = {
    "full_name": "Aisha Sharma",
    "headline": "UG Diploma in Interactive Video Game Design & Development",
    "title_line": "Gameplay Programmer",
    "institute_education": {
        "title": "UG Diploma in Interactive Video Game Design & Development (2 yrs)",
        "institute": "Indian Institute Of Creative Technologies, Mumbai",
        "detail": "Batch 01 | Batch Year 2025 | Year of Passing: December 2027",
    },
    "location": "Pune, Maharashtra, India",
    "phone": "+91-98765-43210",
    "email": "aisha.sharma@example.com",
    "links": [("LinkedIn", "https://linkedin.com/in/aishasharma"), ("Portfolio", "https://aishasharma.dev")],
    "target_roles": ["Gameplay Programmer", "Unity Developer", "Unreal Developer"],
    "roles_prioritised": True,
    "summary": (
        "Game design graduate with hands-on experience building gameplay systems and level layouts in Unity "
        "and Unreal Engine. Comfortable moving between design documentation, scripting, and playtesting to "
        "ship polished, fun mechanics on tight deadlines."
    ),
    "education": [
        {
            "qualification": "Bachelor of Engineering", "stream": "Computer Engineering",
            "institution": "Pune Institute of Technology", "university_or_board": "Savitribai Phule Pune University",
            "completion_month": "2025-05", "grade": "8.4 CGPA",
        },
    ],
    "software_skills": ["Unity", "Unreal Engine", "C#", "Blender", "Git"],
    "soft_skills": [
        {"name": "Communication", "level": 3, "label": "Advanced"},
        {"name": "Team Collaboration", "level": 3, "label": "Advanced"},
        {"name": "Problem Solving", "level": 2, "label": "Intermediate"},
    ],
    "projects": [
        {
            "title": "Echoes of the Vault", "project_url": "https://aishasharma.dev/echoes", "project_type": "Personal Project",
            "tools_line": "Unity, C#, Blender",
            "description": "Solo-developed a 2D puzzle-platformer with a light/shadow mechanic; shipped a 6-level vertical slice.",
        },
        {
            "title": "Skyline Racer", "project_url": None, "project_type": "Group Project", "tools_line": "Unreal Engine, Blueprints",
            "description": "Team of 4 arcade racer — designed the track layout and tuned vehicle handling.",
        },
    ],
    "experience": [
        {
            "title": "Game Design Intern", "organization": "Lakshya Digital", "employment_type": "Internship",
            "start_month": "2025-06", "end_month": "2025-12",
            "description": "Supported level layout and balancing for a mobile title; documented design specs for the art team.",
        },
    ],
    "certifications": [
        {"name": "Unity Certified User: Programmer", "issuing_organization": "Unity Technologies", "issue_date": "2025-03"},
        {"name": "Game Design Fundamentals", "issuing_organization": "Coursera", "issue_date": "2024-11"},
    ],
    "awards": [
        {"title": "Best Student Project — Game Jam 2025", "issuer": "IICT", "award_date": "2025-09"},
    ],
}


def render_sample_html(template_code: str, paper: bool = False) -> str:
    """A fixed, fictional profile rendered through the real pipeline — lets
    the template picker show what each option actually produces instead of
    a static screenshot that can silently drift out of sync."""
    if paper:
        return render_html(template_code, _SAMPLE_CONTEXT, standalone=False, preview=True)
    return render_html(template_code, _SAMPLE_CONTEXT, standalone=True)


def _profile_photo(profile: StudentProfile) -> tuple[str | None, str | None]:
    """Local file path for the PDF renderer, and a data URI for the on-screen preview.
    Missing or unsupported files are skipped so the resume still generates."""
    asset = profile.profile_photo
    if asset is None:
        return None, None
    path = get_storage().absolute_path(asset.storage_path)
    if not path.is_file():
        return None, None
    mime = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png"}.get(path.suffix.lower())
    if mime is None:
        return None, None
    data_uri = f"data:{mime};base64," + base64.b64encode(path.read_bytes()).decode("ascii")
    return path.as_posix(), data_uri


def render_html(template_code: str, context: dict, *, standalone: bool, preview: bool = False) -> str:
    """`standalone=True` produces a full shareable web page (used for the
    website deliverable); `standalone=False` produces the same content sized
    for xhtml2pdf's A4 page box (used for the PDF deliverable); `preview=True` is
    that same A4 content drawn as a paper page for on-screen review."""
    template_code = resolve_template_code(template_code)
    template = _env.get_template("resume_base.html")
    return template.render(
        css=_THEME_CSS[template_code], standalone=standalone, preview=preview,
        logo=_LOGO if (standalone or preview) else _LOGO_FILE, favicon=_FAVICON,
        photo=context.get("photo_data") if (standalone or preview) else context.get("photo_path"),
        layout="classic" if template_code == "classic-ats" else "modern",
        # Capitals are written into the text (not done with CSS) so the PDF and the on-screen version match exactly.
        upper_name=template_code == "classic-ats",
        upper_sections=template_code == "classic-ats",
        **context,
    )


# The website deliverable is a modern portfolio page, not a resume. Each resume
# template code the picker offers maps onto an accent palette, so the existing
# "choose a template" step still decides the site's colour.
_PORTFOLIO_THEMES = {
    "classic-ats": {"accent": "#0ea5e9", "accent2": "#14b8a6"},     # sky / teal
    "modern-minimal": {"accent": "#6366f1", "accent2": "#a855f7"},  # indigo / violet
}


_MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
_MONTH_NAMES = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]


def _month_label(value) -> str:
    """'2025-06' (or a date) -> 'Jun 2025'; anything else is shown as entered."""
    if not value:
        return ""
    if hasattr(value, "year") and hasattr(value, "month"):
        return f"{_MONTHS[value.month - 1]} {value.year}"
    try:
        year, month = str(value).split("-")[:2]
        return f"{_MONTHS[int(month) - 1]} {year}"
    except (ValueError, IndexError):
        return str(value)


_env.filters["month_label"] = _month_label


def render_portfolio_html(template_code: str | None, profile: StudentProfile) -> str:
    """A modern single-page portfolio site (hero, about, skills, project
    cards, timeline, contact) built from the same profile data as the
    resume — shown in full, not trimmed to a page."""
    context = build_resume_context(profile, web=True)
    name_parts = [part for part in context["full_name"].split() if part]
    context["initials"] = "".join(part[0] for part in (name_parts[:1] + name_parts[-1:])).upper() or "?"
    context["first_name"] = name_parts[0] if name_parts else context["full_name"]
    theme = _PORTFOLIO_THEMES[resolve_template_code(template_code)]
    return _env.get_template("portfolio_site.html").render(**theme, favicon=_FAVICON, **context)


def render_pdf_bytes(html: str) -> bytes:
    buffer = BytesIO()
    result = pisa.CreatePDF(src=html, dest=buffer)
    if result.err:
        raise RuntimeError(f"PDF generation failed ({result.err} error(s))")
    return buffer.getvalue()


def render_pdf_single_page(template_code: str, profile: StudentProfile) -> bytes:
    return render_pdf_with_preview(template_code, profile)[0]


def render_pdf_with_preview(template_code: str, profile: StudentProfile) -> tuple[bytes, str]:
    """Returns the one-page PDF plus an HTML rendering of the very same content
    (same template, same trimming level) for the on-screen preview.

    The "one page, mechanically" requirement, actually enforced: renders
    at each truncation level in turn and keeps the first result that's
    genuinely one PDF page. Content caps alone can't guarantee this for
    every profile (a maxed-out summary plus several long experience entries
    can still overflow at level 0), so this measures the real output rather
    than hoping the caps were tight enough."""
    pdf_bytes, context = b"", {}
    for level in range(len(_TRUNCATION_LEVELS)):
        context = build_resume_context(profile, level=level)
        html = render_html(template_code, context, standalone=False)
        pdf_bytes = render_pdf_bytes(html)
        if len(PdfReader(BytesIO(pdf_bytes)).pages) <= 1:
            break
    # If every level overflowed, the most aggressively trimmed version is returned
    # rather than silently serving level 0's.
    return pdf_bytes, render_html(template_code, context, standalone=False, preview=True)


def auto_generate_and_store_resume_pdf(db, profile: StudentProfile) -> tuple[bytes, str]:
    """Auto-generates a student's official ATS resume PDF from their latest profile state,
    stores the PDF and preview asset, links or updates their GeneratedResume record, and
    returns (pdf_bytes, filename) for email attachment or download."""
    from app.models.student import GeneratedResume, GeneratedResumeKind
    from app.models.system import FileAsset
    from app.services.file_storage import get_storage

    existing_gen = (
        db.query(GeneratedResume)
        .filter(GeneratedResume.student_id == profile.id, GeneratedResume.kind == GeneratedResumeKind.PDF)
        .order_by(GeneratedResume.id.desc())
        .first()
    )

    template_code = existing_gen.template_code if (existing_gen and existing_gen.template_code) else "classic-ats"
    pdf_bytes, preview_html = render_pdf_with_preview(template_code, profile)

    storage = get_storage()
    clean_code = "".join(c for c in (profile.student_code or f"student_{profile.id}") if c.isalnum() or c in "-_")
    filename = f"{clean_code}-resume.pdf"
    preview_filename = f"{clean_code}-resume-preview.html"

    storage_path, checksum = storage.save_bytes(
        pdf_bytes, subdir=f"generated-resumes/{profile.id}", original_filename=filename
    )
    preview_bytes = preview_html.encode("utf-8")
    preview_path, preview_checksum = storage.save_bytes(
        preview_bytes, subdir=f"generated-resumes/{profile.id}", original_filename=preview_filename
    )

    if existing_gen:
        if existing_gen.file_asset:
            existing_gen.file_asset.storage_path = storage_path
            existing_gen.file_asset.size_bytes = len(pdf_bytes)
            existing_gen.file_asset.checksum_sha256 = checksum
            existing_gen.file_asset.filename = filename
        else:
            asset = FileAsset(
                owner_user_id=profile.user_id, filename=filename, content_type="application/pdf",
                size_bytes=len(pdf_bytes), storage_path=storage_path, checksum_sha256=checksum,
            )
            db.add(asset)
            db.flush()
            existing_gen.file_asset_id = asset.id

        if existing_gen.preview_asset:
            existing_gen.preview_asset.storage_path = preview_path
            existing_gen.preview_asset.size_bytes = len(preview_bytes)
            existing_gen.preview_asset.checksum_sha256 = preview_checksum
            existing_gen.preview_asset.filename = preview_filename
        else:
            preview_asset = FileAsset(
                owner_user_id=profile.user_id, filename=preview_filename, content_type="text/html",
                size_bytes=len(preview_bytes), storage_path=preview_path, checksum_sha256=preview_checksum,
            )
            db.add(preview_asset)
            db.flush()
            existing_gen.preview_asset_id = preview_asset.id
    else:
        asset = FileAsset(
            owner_user_id=profile.user_id, filename=filename, content_type="application/pdf",
            size_bytes=len(pdf_bytes), storage_path=storage_path, checksum_sha256=checksum,
        )
        db.add(asset)
        db.flush()

        preview_asset = FileAsset(
            owner_user_id=profile.user_id, filename=preview_filename, content_type="text/html",
            size_bytes=len(preview_bytes), storage_path=preview_path, checksum_sha256=preview_checksum,
        )
        db.add(preview_asset)
        db.flush()

        gen_row = GeneratedResume(
            student_id=profile.id,
            kind=GeneratedResumeKind.PDF,
            template_code=template_code,
            file_asset_id=asset.id,
            preview_asset_id=preview_asset.id,
        )
        db.add(gen_row)
        db.flush()

    return pdf_bytes, filename

