"""Import every model module so Base.metadata sees the full schema —
required for Alembic autogenerate and for the dev bootstrap script."""

from app.db.base import Base  # noqa: F401

from app.models.auth import Role, Permission, RolePermission, User, UserRole  # noqa: F401
from app.models.menu import Menu, RoleMenu  # noqa: F401
from app.models.program import (  # noqa: F401
    Program, Skill, ProgramSkill, ProgramRequiredLink, ProgramProject,
    ProgramCareer, ProgramDeclarationLine, ProgramStatus, SkillCategory, LinkType,
    ProgramObjective, ProgramFeature, ProgramUSP, ProgramEnrollmentStep,
    ProgramOpportunityCategory, ProgramOpportunityRole,
)
from app.models.academic import (  # noqa: F401
    Teacher, Batch, BatchAssignmentLog, BatchStatus, AssignmentAction,
)
from app.models.student import (  # noqa: F401
    StudentProfile, StudentEducation, ProfessionalProfile, StudentSkill,
    StudentProject, ProjectSkill, StudentExperience, Certification, StudentAward,
    PlacementPreference, Resume, StudentDeclarationAcceptance,
    Gender, ApprovalStatus, ProficiencyLevel, SkillKind,
)
from app.models.placement import (  # noqa: F401
    Company, JobSource, Job, JobSkill, StudentJobApplication, ExtractionRun,
    EmploymentType, ApplicationStatus, ExtractionRunStatus, ExtractionTrigger,
)
from app.models.ai import (  # noqa: F401
    AIJobRecord, AIProviderConfig, ResumeExtraction, PortfolioGeneration, JobMatchResult,
    AIJobKind, AIJobStatus, ExtractionReviewStatus, PortfolioStatus,
)
from app.models.workflow import (  # noqa: F401
    ApprovalRequest, ApprovalHistory, Notification,
    EntityType, ApprovalStatusValue, NotificationType,
)
from app.models.system import (  # noqa: F401
    AuditLog, SystemConfig, FileAsset, RosterImportBatch, LinkVerificationResult,
    RosterImportStatus,
)
from app.models.tender import (  # noqa: F401
    TenderSearchRun, TenderSearchResult, TenderEmailRecipient,
)

__all__ = ["Base"]
