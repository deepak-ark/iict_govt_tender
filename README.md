# IICT Resume & Placement Platform

Full-stack scaffold: Angular front end, Python/FastAPI back end, MySQL, Celery/Redis for background work, DeepSeek behind a provider-agnostic AI gateway.

- [`backend/`](backend/README.md) — FastAPI API, SQLAlchemy models, the AI gateway, Celery tasks, and the database-driven job-extraction scheduler.
- [`frontend/`](frontend/README.md) — Angular app. UI ported from `iict-student.zip`, same CSS/branding, wired to the live API.

## What's actually wired end-to-end (verified against a running instance)

- Auth (JWT) + RBAC, seeded with the 5 roles and permission set from the architecture plan.
- The 12-step student wizard, persisted, including the per-program **dynamic required-links rule** (LinkedIn + Portfolio always compulsory; the third link — GitHub/YouTube/ArtStation/Behance — varies by program, confirmed live in this build).
- Curriculum-fixed project picker, per-field character caps, latest-2-in-CV display rule, pre-submission checklist, and the submit → faculty-approval flow with real notifications.
- Resume upload → async AI extraction (Celery) → field-level diff → student accept/reject → profile patch. Needs a worker + Redis running to actually process (see backend/README); the upload/diff/accept API surface is fully built and tested against SQLite.
- Placement CRM: job sources per program, a **database-driven Celery Beat scheduler** (change the default time or a per-source override via the API/UI, no redeploy), and the extraction log (execution time, counts, errors) the brief asked for.
- Hybrid job matching (deterministic skill/preference score, weighted and explainable) feeding the Opportunities page.

## Quickest way to run it

```bash
cd backend
docker compose up --build   # MySQL + Redis + API + worker + beat
# in another shell, once the API container is healthy:
docker compose exec api python -m app.scripts.seed

cd ../frontend
npm install
npm start                   # http://localhost:4200
```

Demo logins (from the seed script): `admin@iict.example` / `ChangeMe123!` (Super Admin). Create a student login via `POST /api/v1/auth/register` with `role_code: "student"`, then create their `student_profiles` row the way a roster import would (see `backend/app/scripts/seed.py` for the shape) — the roster-import endpoint itself (bulk Excel → auto-fill) is the one piece from the call transcript not yet built; everything downstream of "a student profile exists" is live.

## What's next (not built in this pass)

- Roster Excel import endpoint (bulk create `student_profiles` + `teacher_batches` mapping from the sheet the client is sending).
- Link verification wiring into the submit flow (the service exists in `app/services/link_verification.py`, not yet called from an endpoint).
- Portfolio generation (`portfolio_generations` table + AI job exist; template rendering isn't built).
- Admin console as a screen distinct from Placement CRM (currently only the TPA/Placement side has a dedicated UI, matching where the zip prototype itself was furthest along).
- Full Alembic migration history (the seed script uses `create_all` for local dev; run `alembic revision --autogenerate` before a real deployment).
