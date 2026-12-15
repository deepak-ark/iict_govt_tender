from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db, require_role
from app.core.exceptions import NotFoundError, ValidationAppError
from app.models.auth import Permission, Role, RolePermission, User
from app.models.menu import Menu, RoleMenu
from app.schemas.menu import MenuOut, RoleMenuMatrixOut, RoleOut, UpdateRoleMenusIn

router = APIRouter(prefix="/menus", tags=["menus"])

# Super Admin is left out of the editable role list. Menu Access itself is
# not a row in that matrix (the nav shows it from the role). The other four
# links below are fixed for this role and are not taken from role_menus.
_LOCKED_ROLE_CODE = "super_admin"

# What a role needs on the API side to actually use a menu. Giving a role a menu on the Menu Access screen also
# grants these (never removes any), so a menu that shows up in the nav always works instead of failing with
# "Missing permission". The student menus use the student's own profile and need nothing extra.
MENU_PERMISSIONS: dict[str, list[str]] = {
    "ai_job_finder": ["placement.view", "placement.manage", "job.view", "program.view", "student.view", "batch.view"],
    "placement_crm": ["placement.view", "placement.manage", "job.view", "job.create", "job.update"],
    "programs": ["program.view", "program.create", "program.update", "program.publish", "skill.view"],
    "batches": ["batch.view", "batch.create", "batch.update", "program.view"],
    "teacher_assignment": ["teacher.view", "teacher.assign", "batch.view", "batch.reassign", "program.view"],
    "integrations": ["placement.view", "placement.manage"],
    "user_management": ["user.view", "user.create"],
    "request_analytics": ["reports.view", "program.view", "batch.view"],
    "approved_submissions": ["student.view", "program.view", "batch.view"],
    "resume_review": ["student.view", "student.approve", "student.reject", "program.view", "batch.view"],
    "students": ["student.view", "program.view", "batch.view"],
}


def grant_menu_permissions(db: Session, role: Role, menu_codes) -> list[str]:
    """Adds to `role` any permission its menus need and it does not have yet. Returns the codes it added."""
    wanted = {code for m in menu_codes for code in MENU_PERMISSIONS.get(m, [])}
    if not wanted:
        return []
    have = {rp.permission.code for rp in db.query(RolePermission).filter(RolePermission.role_id == role.id)}
    added = []
    for perm in db.query(Permission).filter(Permission.code.in_(wanted - have)).all():
        db.add(RolePermission(role_id=role.id, permission_id=perm.id))
        added.append(perm.code)
    return sorted(added)
_SUPER_ADMIN_MENU_CODES = ("programs", "batches", "integrations", "user_management")


@router.get("/me", response_model=list[MenuOut])
def get_my_menus(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Drives the Angular nav: every menu the logged-in user's role(s) have
    been granted, so a role change in the Super Admin's Menu Access screen
    takes effect for that user on their next login/app load — no code
    deploy or hardcoded per-role template needed."""
    if _LOCKED_ROLE_CODE in current_user.role_codes():
        return sorted(db.query(Menu).all(), key=lambda m: m.sort_order)

    role_ids = [ur.role_id for ur in current_user.roles]
    if not role_ids:
        return []
    menus = (
        db.query(Menu)
        .join(RoleMenu, RoleMenu.menu_id == Menu.id)
        .filter(RoleMenu.role_id.in_(role_ids))
        .distinct()
        .all()
    )
    return sorted(menus, key=lambda m: m.sort_order)


@router.get("/matrix", response_model=RoleMenuMatrixOut, dependencies=[Depends(require_role("super_admin"))])
def get_role_menu_matrix(db: Session = Depends(get_db)):
    roles = db.query(Role).filter(Role.code != _LOCKED_ROLE_CODE).order_by(Role.id).all()
    menus = sorted(db.query(Menu).all(), key=lambda m: m.sort_order)

    assignments: dict[str, list[str]] = {r.code: [] for r in roles}
    role_ids = {r.id for r in roles}
    rows = db.query(RoleMenu).filter(RoleMenu.role_id.in_(role_ids)).all() if role_ids else []
    menu_by_id = {m.id: m for m in menus}
    role_by_id = {r.id: r for r in roles}
    for row in rows:
        role = role_by_id.get(row.role_id)
        menu = menu_by_id.get(row.menu_id)
        if role and menu:
            assignments[role.code].append(menu.code)

    return RoleMenuMatrixOut(
        roles=[RoleOut(id=r.id, code=r.code, name=r.name) for r in roles],
        menus=[MenuOut.model_validate(m) for m in menus],
        assignments=assignments,
    )


@router.put("/roles/{role_id}", response_model=list[str], dependencies=[Depends(require_role("super_admin"))])
def set_role_menus(role_id: int, payload: UpdateRoleMenusIn, db: Session = Depends(get_db)):
    """Replaces the given role's entire menu set with menu_codes — the
    matrix screen sends the full checked set per row on every save, so this
    is a full replace rather than an incremental add/remove."""
    role = db.get(Role, role_id)
    if role is None:
        raise NotFoundError("Role", role_id)
    if role.code == _LOCKED_ROLE_CODE:
        raise ValidationAppError("Super Admin's menu access is fixed and can't be edited.")

    menus = db.query(Menu).filter(Menu.code.in_(payload.menu_codes)).all() if payload.menu_codes else []
    found_codes = {m.code for m in menus}
    unknown = set(payload.menu_codes) - found_codes
    if unknown:
        raise ValidationAppError(f"Unknown menu code(s): {', '.join(sorted(unknown))}")

    db.query(RoleMenu).filter(RoleMenu.role_id == role.id).delete()
    for menu in menus:
        db.add(RoleMenu(role_id=role.id, menu_id=menu.id))
    grant_menu_permissions(db, role, found_codes)
    db.commit()

    return sorted(found_codes)
