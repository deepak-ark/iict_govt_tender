from fastapi import APIRouter

from app.api.v1 import (
    academic, admin_requests, approvals, auth, bulk_upload, extraction_runs, faculty_dashboard, job_finder, job_sources, jobs,
    linkedin_integration, menus, programs, resumes, scheduler_admin, students, tenders, user_management,
)

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(bulk_upload.router)
api_router.include_router(programs.router)
api_router.include_router(programs.skills_router)
api_router.include_router(academic.router)
api_router.include_router(students.router)
api_router.include_router(resumes.router)
api_router.include_router(jobs.router)
api_router.include_router(job_sources.router)
api_router.include_router(job_finder.router)
api_router.include_router(tenders.router)
api_router.include_router(extraction_runs.router)
api_router.include_router(scheduler_admin.router)
api_router.include_router(approvals.router)
api_router.include_router(linkedin_integration.router)
api_router.include_router(user_management.router)
api_router.include_router(faculty_dashboard.router)
api_router.include_router(admin_requests.router)
api_router.include_router(menus.router)
