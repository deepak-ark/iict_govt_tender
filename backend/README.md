# IICT Resume & Placement Platform — Backend

FastAPI + SQLAlchemy + MySQL + Celery/Redis. Provider-agnostic AI gateway
(DeepSeek wired for MVP+1; OpenAI/Claude adapters exist behind the same
interface). See the root-level `IICT Platform Plan` document for the full
architecture rationale.

## Local setup

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows
pip install -r requirements.txt
copy .env.example .env          # then fill in DEEPSEEK_API_KEY etc.
```

### Fastest path: Docker Compose (MySQL + Redis + API + worker + beat + web)

```bash
docker compose up --build
```

Then open **http://localhost:8080** — the `web` service builds the Angular app
and serves it via nginx, which reverse-proxies `/api` and `/media` through to
the `api` container, so the whole app (UI + API) lives behind one port. The
API alone is also reachable directly on `http://localhost:8000` for
debugging, and phpMyAdmin moved to `http://localhost:8081` to free up 8080.

### Running natively against a local MySQL + Redis

1. Create the database: `CREATE DATABASE iict_resume CHARACTER SET utf8mb4;`
2. Point `.env` at it (`DB_HOST`, `DB_USER`, `DB_PASSWORD`, ...).
3. Apply the schema:
   ```bash
   alembic revision --autogenerate -m "initial schema"
   alembic upgrade head
   ```
   (or, for a quick local dev bootstrap without Alembic: `python -m app.scripts.seed`,
   which calls `Base.metadata.create_all` before seeding.)
4. Seed roles/permissions/a sample program/a super admin login:
   ```bash
   python -m app.scripts.seed
   ```
5. Run the API:
   ```bash
   uvicorn app.main:app --reload --port 8000
   ```
6. Run a worker and beat (separate terminals — this is what actually
   processes resume uploads and runs the morning job extraction):
   ```bash
   celery -A app.workers.celery_app worker --loglevel=info
   celery -A app.workers.celery_app beat --loglevel=info --scheduler app.workers.scheduler:DatabaseScheduler
   ```

API docs: `http://localhost:8000/docs`

## Email notifications

Choose AWS SES, Mandrill, or Microsoft Graph with `EMAIL_PROVIDER` in `.env`.
SES is the default.

AWS SES:

```dotenv
EMAIL_PROVIDER=ses
AWS_ACCESS_KEY_ID=your-access-key-id
AWS_SECRET_ACCESS_KEY=your-secret-access-key
AWS_SES_REGION=ap-south-1
# Optional. Set only for temporary credentials or a configuration set.
AWS_SESSION_TOKEN=
AWS_SES_CONFIGURATION_SET=
NOTIFY_FROM_EMAIL=noreply@your-verified-domain.example
NOTIFY_FROM_NAME=IICT Resume Platform
NOTIFY_ADMIN_EMAILS=admin@example.com
```

The sender address (or its domain) must be a verified identity in the same
SES region. While the account is in the SES sandbox, recipient addresses must
be verified too.

Mandrill:

```dotenv
EMAIL_PROVIDER=mandrill
MANDRILL_API_KEY=your-mandrill-api-key
NOTIFY_FROM_EMAIL=noreply@your-verified-domain.example
NOTIFY_FROM_NAME=IICT Resume Platform
NOTIFY_ADMIN_EMAILS=admin@example.com
```

The sender address must belong to a domain configured and verified in your
Mandrill account.

Microsoft Graph (Azure):

```dotenv
EMAIL_PROVIDER=azure
GRAPH_TENANT_ID=your-tenant-id
GRAPH_CLIENT_ID=your-application-client-id
GRAPH_CLIENT_SECRET=your-client-secret
GRAPH_SENDER_EMAIL=mailbox@your-domain.example
```

The Azure app registration requires the Microsoft Graph `Mail.Send`
application permission with admin consent. Restart the API and Celery workers
after changing providers or credentials.

## Where things live

- `app/models/` — SQLAlchemy schema, one file per domain (auth, program, academic, student, placement, ai, workflow, system).
- `app/services/ai/` — the provider-agnostic gateway. `gateway.py` is the only import point; `providers/` holds the DeepSeek/OpenAI/Claude adapters.
- `app/services/resume_extraction.py` — resume text → AI → field-level diff. Never writes to the student profile directly; see `app/api/v1/resumes.py`'s `/accept` endpoint for the only place accepted fields get applied.
- `app/services/job_extraction.py` — fetches a configured `JobSource` URL, extracts postings via the AI gateway, upserts `Job`/`JobSkill`.
- `app/services/matching.py` — hybrid deterministic+semantic job match scoring.
- `app/workers/scheduler.py` — **the configurable scheduler**. A custom Celery Beat `Scheduler` subclass that rebuilds the job-extraction schedule from the database every 30s, so `PUT /api/v1/scheduler/config` (global default) or `PATCH /api/v1/job-sources/{id}` (per-source override) change *when* extraction runs without a redeploy.
- `app/workers/tasks/` — the two Celery tasks (`process_resume_extraction`, `extract_jobs_for_source`), both with retry/backoff and failure notification.
- `app/api/v1/` — one router per resource; `app/api/deps.py` has the RBAC dependency (`require_permission("resource.action")`) every mutating route uses.

## Configuring the scheduler

```bash
curl -X PUT http://localhost:8000/api/v1/scheduler/config \
  -H "Authorization: Bearer <admin token>" -H "Content-Type: application/json" \
  -d '{"default_cron": "30 6 * * *"}'
```

Per-source override (e.g. a source that should run twice a day, independent of the global default):

```bash
curl -X PATCH http://localhost:8000/api/v1/job-sources/1 \
  -H "Authorization: Bearer <admin token>" -H "Content-Type: application/json" \
  -d '{"program_id": 1, "label": "...", "url": "...", "cron_override": "0 7,15 * * *"}'
```

Manual run (doesn't wait for the schedule): `POST /api/v1/job-sources/{id}/run-now`.
