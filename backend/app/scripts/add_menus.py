"""One-off: creates the new menus/role_menus tables (via create_all — safe
to re-run, never touches an existing table) and seeds EVERY nav item that's
now DB-driven with the same role visibility the Angular nav already
hardcoded, so nothing changes for existing users until a Super Admin
actually edits the new Menu Access screen. "Menu Access" itself, and the
top-level auth/admin shell, stay fixed to super_admin and are not menus.

Run with: python -m app.scripts.add_menus
"""
from app.db.session import SessionLocal, engine
from app.models import Base
from app.models.auth import Role
from app.models.menu import Menu, RoleMenu

MENUS = [
    {"code": "student_form", "label": "Student Form", "route_path": "/wizard/personal-info", "sort_order": 1, "roles": ["student"]},
    {"code": "opportunities", "label": "Opportunities", "route_path": "/opportunities", "sort_order": 2, "roles": ["student"]},
    {"code": "application_history", "label": "Application History", "route_path": "/application-history", "sort_order": 3, "roles": ["student"]},
    {"code": "cv_records", "label": "CV Records", "route_path": "/cv-records", "sort_order": 4, "roles": ["student"]},
    {"code": "generate_resume", "label": "Generate Resume", "route_path": "/resume-preview", "sort_order": 5, "roles": ["student"]},
    {"code": "placement_crm", "label": "Placement CRM", "route_path": "/placement-crm", "sort_order": 10, "roles": ["tpa", "admin"]},
    {"code": "ai_job_finder", "label": "AI Job Finder", "route_path": "/job-finder", "sort_order": 11, "roles": ["tpa", "admin"]},
    {"code": "programs", "label": "Programs", "route_path": "/admin/programs", "sort_order": 15, "roles": []},
    {"code": "batches", "label": "Batches", "route_path": "/admin/batches", "sort_order": 20, "roles": ["admin"]},
    {"code": "teacher_assignment", "label": "Teacher Assignment", "route_path": "/admin/teacher-assignment", "sort_order": 30, "roles": ["admin"]},
    {"code": "integrations", "label": "Integrations", "route_path": "/admin/integrations", "sort_order": 35, "roles": []},
    {"code": "user_management", "label": "User Management", "route_path": "/admin/users", "sort_order": 40, "roles": ["admin"]},
    {"code": "request_analytics", "label": "Request Analytics", "route_path": "/admin/requests", "sort_order": 50, "roles": ["tpa", "admin"]},
    {"code": "approved_submissions", "label": "Approved Submissions", "route_path": "/approved", "sort_order": 60, "roles": ["tpa", "admin"]},
    {"code": "resume_review", "label": "Resume Review", "route_path": "/faculty/review", "sort_order": 70, "roles": ["teacher"]},
    {"code": "students", "label": "Students", "route_path": "/faculty/students", "sort_order": 75, "roles": ["teacher"]},
]


def run():
    Base.metadata.create_all(bind=engine)

    db = SessionLocal()
    try:
        roles_by_code = {r.code: r for r in db.query(Role).all()}

        for spec in MENUS:
            menu = db.query(Menu).filter(Menu.code == spec["code"]).one_or_none()
            if menu is None:
                menu = Menu(
                    code=spec["code"], label=spec["label"],
                    route_path=spec["route_path"], sort_order=spec["sort_order"],
                )
                db.add(menu)
                db.flush()
                print(f"created menu {spec['code']}")
            else:
                menu.label, menu.route_path, menu.sort_order = spec["label"], spec["route_path"], spec["sort_order"]

            existing_role_ids = {
                rm.role_id for rm in db.query(RoleMenu).filter(RoleMenu.menu_id == menu.id).all()
            }
            for role_code in spec["roles"]:
                role = roles_by_code.get(role_code)
                if role is None:
                    print(f"  WARNING: role '{role_code}' not found, skipping")
                    continue
                if role.id not in existing_role_ids:
                    db.add(RoleMenu(role_id=role.id, menu_id=menu.id))
                    print(f"  granted {spec['code']} -> {role_code}")

        db.commit()
        print("done")
    finally:
        db.close()


if __name__ == "__main__":
    run()
