"""A student's target job roles come from the Career Opportunities the Super
Admin set up on the student's programme (each programme has categories, each
category has roles). The student doesn't type any — they click the roles
they care about, and the order they click in is their priority (1-3), stored
in PlacementPreference.role_priority_1..3."""
from app.models.student import StudentProfile

MAX_PRIORITIES = 3


def roles_for_program(program) -> list[str]:
    """A programme's job targets: every role across its career-opportunity categories, in the admin's order, repeats removed."""
    if program is None:
        return []
    seen: set[str] = set()
    roles: list[str] = []
    for category in sorted(program.opportunity_categories, key=lambda c: (c.sort_order, c.id)):
        for role in sorted(category.roles, key=lambda r: (r.sort_order, r.id)):
            text = (role.text or "").strip()
            if text and text.lower() not in seen:
                seen.add(text.lower())
                roles.append(text)
    return roles


def available_roles_for(profile: StudentProfile) -> list[str]:
    """Every role across the programme's career-opportunity categories, in the
    order the admin arranged them (category first, then role), repeats removed.
    Empty if the student has no programme or it lists no roles."""
    return roles_for_program(profile.program)


def resolve_role_picks(profile: StudentProfile, requested: list[str | None]) -> list[str]:
    """Maps picked role names onto the programme's roles (canonical spelling),
    dropping blanks and repeats and keeping the order. Raises ValueError with
    the first name that isn't one of the programme's roles."""
    by_lower = {role.lower(): role for role in available_roles_for(profile)}
    picks: list[str] = []
    for name in requested:
        if not name or not name.strip():
            continue
        canonical = by_lower.get(name.strip().lower())
        if canonical is None:
            raise ValueError(name.strip())
        if canonical not in picks:
            picks.append(canonical)
    return picks[:MAX_PRIORITIES]


def selected_roles_for(profile: StudentProfile) -> list[str]:
    """The student's saved picks, highest priority first — silently skipping any
    that the programme no longer lists (an admin may have removed a role)."""
    pref = profile.placement_preference
    if pref is None:
        return []
    saved = [pref.role_priority_1, pref.role_priority_2, pref.role_priority_3]
    by_lower = {role.lower(): role for role in available_roles_for(profile)}
    picks: list[str] = []
    for name in saved:
        canonical = by_lower.get((name or "").strip().lower())
        if canonical and canonical not in picks:
            picks.append(canonical)
    return picks


def target_roles_for(profile: StudentProfile) -> list[str]:
    """The roles to show employers and match jobs against: the student's
    prioritised picks if they've made any, otherwise the programme's full list."""
    return selected_roles_for(profile) or available_roles_for(profile)
