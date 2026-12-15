"""Idempotent dev/demo seed: roles, permissions, one demo login per role,
one sample program (mirroring the iict-student.zip prototype's "UG Diploma
in Interactive Video Game Design & Development"), its skills/links/projects,
a batch, a job source, and the default scheduler config.

Run with:  python -m app.scripts.seed
"""
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.db.session import SessionLocal
from app.models import Base
from app.db.session import engine
from app.models.academic import AssignmentAction, Batch, BatchAssignmentLog, Teacher
from app.models.auth import Permission, Role, RolePermission, User, UserRole
from app.models.placement import JobSource
from app.models.program import (
    LinkType, Program, ProgramCareer, ProgramDeclarationLine, ProgramProject,
    ProgramRequiredLink, ProgramSkill, ProgramStatus, Skill, SkillCategory,
)
from app.models.student import StudentProfile
from app.models.system import SystemConfig
from app.services.declarations import ensure_default_declarations
from app.workers.scheduler import DEFAULT_CRON_CONFIG_KEY

ROLES = [
    ("student", "Student"),
    ("teacher", "Teacher"),
    ("admin", "Admin"),
    ("tpa", "TPA"),
    ("super_admin", "Super Admin"),
]

PERMISSIONS = [
    "program.view", "program.create", "program.update", "program.delete", "program.publish",
    "skill.view", "skill.create", "skill.update", "skill.delete",
    "batch.view", "batch.create", "batch.update", "batch.reassign",
    "student.view", "student.update", "student.approve", "student.reject",
    "teacher.view", "teacher.assign",
    "placement.view", "placement.manage", "placement.approve",
    "job.view", "job.create", "job.update",
    "portfolio.generate", "portfolio.approve", "portfolio.download",
    "reports.view", "reports.export",
    "user.view", "user.create",
]

# Minimal viable mapping for the MVP; extend freely — RBAC lives in the DB.
ROLE_PERMISSIONS = {
    "super_admin": PERMISSIONS,
    "admin": PERMISSIONS,  # an Admin can do everything a Super Admin can
    "tpa": ["program.view", "skill.view", "batch.view", "student.view", "placement.view", "placement.manage", "placement.approve", "job.view", "job.create", "job.update", "portfolio.generate", "portfolio.approve", "portfolio.download", "reports.view", "reports.export"],
    "teacher": ["program.view", "skill.view", "batch.view", "student.view", "student.approve", "student.reject", "reports.view"],
    "student": ["program.view", "skill.view", "job.view"],
}

# One demo login per role, same password for all — this is throwaway dev
# data, not a credential policy. (email, full_name, role_code)
DEMO_PASSWORD = "ChangeMe123!"
DEMO_USERS = [
    ("admin@iict.example", "Platform Super Admin", "super_admin"),
    ("ops@iict.example", "Priya Sharma", "admin"),
    ("tpo@iict.example", "Rahul Verma", "tpa"),
    ("faculty@iict.example", "Dr. Rajesh Varma", "teacher"),
    ("student@iict.example", "Tanish Patel", "student"),
]


def _get_or_create_user(db: Session, email: str, full_name: str, role: Role) -> tuple[User, bool]:
    user = db.query(User).filter(User.email == email).one_or_none()
    if user is not None:
        return user, False
    user = User(email=email, hashed_password=hash_password(DEMO_PASSWORD), full_name=full_name, is_active=True, is_verified=True)
    db.add(user)
    db.flush()
    db.add(UserRole(user_id=user.id, role_id=role.id))
    return user, True


def seed():
    Base.metadata.create_all(bind=engine)  # dev convenience; production uses `alembic upgrade head`
    db = SessionLocal()
    try:
        role_objs: dict[str, Role] = {}
        for code, name in ROLES:
            role = db.query(Role).filter(Role.code == code).one_or_none()
            if role is None:
                role = Role(code=code, name=name)
                db.add(role)
                db.flush()
            role_objs[code] = role

        perm_objs: dict[str, Permission] = {}
        for code in PERMISSIONS:
            perm = db.query(Permission).filter(Permission.code == code).one_or_none()
            if perm is None:
                perm = Permission(code=code)
                db.add(perm)
                db.flush()
            perm_objs[code] = perm

        for role_code, perm_codes in ROLE_PERMISSIONS.items():
            role = role_objs[role_code]
            existing = {rp.permission_id for rp in role.permissions}
            for pc in dict.fromkeys(perm_codes):  # de-dupe, preserve order
                perm = perm_objs[pc]
                if perm.id not in existing:
                    db.add(RolePermission(role_id=role.id, permission_id=perm.id))

        # ---- Program, skills, batch (created before the demo users so the
        # teacher/student accounts below can be wired to real program_id /
        # batch_id, instead of dangling unassigned). ----

        program = db.query(Program).filter(Program.code == "UG-GAME-DEV").one_or_none()
        if program is None:
            program = Program(
                name="UG Diploma in Interactive Video Game Design & Development",
                code="UG-GAME-DEV", duration_label="2 yrs", status=ProgramStatus.PUBLISHED,
                description="Seeded to mirror the iict-student.zip prototype's sample data.",
            )
            db.add(program)
            db.flush()

            skill_defs = [
                ("Unity", SkillCategory.SOFTWARE), ("Unreal Engine", SkillCategory.SOFTWARE),
                ("C#", SkillCategory.TECHNICAL), ("C++", SkillCategory.TECHNICAL),
                ("Blender", SkillCategory.SOFTWARE), ("Git", SkillCategory.TECHNICAL),
                ("Game Design", SkillCategory.DOMAIN), ("Level Design", SkillCategory.DOMAIN),
            ]
            for name, category in skill_defs:
                skill = db.query(Skill).filter(Skill.code == name.lower().replace(" ", "-")).one_or_none()
                if skill is None:
                    skill = Skill(name=name, code=name.lower().replace(" ", "-"), category=category)
                    db.add(skill)
                    db.flush()
                db.add(ProgramSkill(program_id=program.id, skill_id=skill.id, is_suggested=True))

            db.add(ProgramRequiredLink(program_id=program.id, link_type=LinkType.LINKEDIN, is_required=True))
            db.add(ProgramRequiredLink(program_id=program.id, link_type=LinkType.PORTFOLIO, is_required=True))
            db.add(ProgramRequiredLink(program_id=program.id, link_type=LinkType.GITHUB, is_required=True))
            db.add(ProgramRequiredLink(program_id=program.id, link_type=LinkType.YOUTUBE, is_required=False))

            db.add(ProgramProject(program_id=program.id, title="Data Acquisition and Display System (Industry Project)", default_tools="Arduino, Inductive Sensor"))
            db.add(ProgramProject(program_id=program.id, title="Virtual Wardrobe (Industry Project)", default_tools="Python, Flask, HTML/CSS"))

            for i, role_title in enumerate(["Game Designer", "Gameplay Programmer", "Level Designer", "Unity Developer", "Unreal Developer", "Game QA Tester"]):
                db.add(ProgramCareer(program_id=program.id, role_title=role_title, sort_order=i))

        # The Student Declaration is generic - one set of statements for every program.
        ensure_default_declarations(db)

        batch = db.query(Batch).filter(Batch.code == "IICT-GAME-2026-01").one_or_none()
        if batch is None:
            batch = Batch(
                program_id=program.id, name="Game Dev Batch 1 (2026)",
                code="IICT-GAME-2026-01", year=2026, capacity=40,
            )
            db.add(batch)
            db.flush()

        if not db.query(JobSource).filter(JobSource.label == "Sample: Lakshya Digital careers").first():
            db.add(JobSource(
                program_id=program.id, label="Sample: Lakshya Digital careers",
                url="https://www.linkedin.com/company/lakshya-digital/jobs/", is_active=True,
            ))

        if not db.query(SystemConfig).filter(SystemConfig.key == DEFAULT_CRON_CONFIG_KEY).first():
            db.add(SystemConfig(
                key=DEFAULT_CRON_CONFIG_KEY, value="0 7 * * *",
                description="Default daily job-extraction time (24h, server timezone). Overridable via PUT /scheduler/config or per-source.",
            ))

        # ---- One demo user per role ----

        created_users: dict[str, User] = {}
        for email, full_name, role_code in DEMO_USERS:
            user, is_new = _get_or_create_user(db, email, full_name, role_objs[role_code])
            created_users[role_code] = user
            if not is_new:
                continue

            if role_code == "teacher":
                # Scoped to the seeded batch, so the Faculty Review screen
                # (and the RBAC batch-scoping on GET /students) has something
                # real to show without any manual assignment step.
                db.flush()
                teacher = Teacher(user_id=user.id, department="Game Design")
                db.add(teacher)
                db.flush()
                batch.current_teacher_id = teacher.id
                db.add(BatchAssignmentLog(
                    batch_id=batch.id, teacher_id=teacher.id, previous_teacher_id=None,
                    action=AssignmentAction.ASSIGNED,
                    performed_by_user_id=created_users["super_admin"].id,
                ))

            elif role_code == "student":
                db.flush()
                if not db.query(StudentProfile).filter(StudentProfile.student_code == "IICT2024-DEMO01").first():
                    db.add(StudentProfile(
                        user_id=user.id, student_code="IICT2024-DEMO01",
                        program_id=program.id, batch_id=batch.id,
                        first_name="Tanish", last_name="Patel",
                        city="Mumbai", state="Maharashtra", country="India",
                    ))

        db.commit()
        print(f"Seed complete. Demo logins (all password: {DEMO_PASSWORD}):")
        for email, full_name, role_code in DEMO_USERS:
            print(f"  {role_code:<12} {email:<22} {full_name}")
    finally:
        db.close()


if __name__ == "__main__":
    seed()
