import time
import traceback
import uuid
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.v1.router import api_router
from app.core.config import settings
from app.core.exceptions import AppError
from app.core.logging import configure_logging, logger
from fastapi.responses import FileResponse
import os

configure_logging()

app = FastAPI(
    title=settings.APP_NAME,
    version="0.1.0",
    description="Core platform API for the IICT Resume Platform.",
    debug=settings.DEBUG,
)

# app.add_middleware(
#     CORSMiddleware,
#     allow_origins=settings.cors_origins_list,
#     allow_credentials=True,
#     allow_methods=["*"],
#     allow_headers=["*"],
# )

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://13.204.185.75",
        "http://localhost:4200",
        "http://127.0.0.1:4200",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Serves uploaded public assets (program cover images, generated portfolio sites).
# A portfolio file can be missing after the storage directory is replaced while the
# database row remains; those are rebuilt from the student profile on request.
_media_root = Path(settings.STORAGE_LOCAL_PATH)
_media_root.mkdir(parents=True, exist_ok=True)


@app.api_route("/media/{file_path:path}", methods=["GET", "HEAD"])
def serve_media(file_path: str):
    root = _media_root.resolve()
    path = (root / file_path).resolve()
    try:
        path.relative_to(root)
    except ValueError:
        raise HTTPException(status_code=404, detail="Not Found")
    if not path.is_file() and file_path.startswith("resume-sites/"):
        from app.services.website_files import restore_website_file
        if restore_website_file(file_path):
            path = (root / file_path).resolve()
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Not Found")
    return FileResponse(path)


@app.middleware("http")
async def request_context_and_logging(request: Request, call_next):
    """Every request gets a request_id (echoed back in the response header)
    so a single log line can be traced end-to-end, and every request is
    timed — cheap, high-value observability for a production service."""
    request_id = str(uuid.uuid4())
    started = time.monotonic()
    with logger.contextualize(request_id=request_id):
        response = await call_next(request)
    duration_ms = int((time.monotonic() - started) * 1000)
    response.headers["X-Request-ID"] = request_id
    logger.bind(
        request_id=request_id, method=request.method, path=request.url.path,
        status_code=response.status_code, duration_ms=duration_ms,
    ).info("request_handled")
    return response


@app.exception_handler(AppError)
async def app_error_handler(request: Request, exc: AppError):
    # Wrapped under "detail" to match FastAPI's own convention (its built-in
    # HTTPException and validation-error responses both use this shape) —
    # every frontend error handler reads `err.error.detail.message`, so an
    # AppError response has to match that or the specific message never
    # surfaces, silently falling back to a generic one instead.
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    """In DEBUG mode returns the full Python traceback as JSON so errors
    are immediately visible in the browser / Postman instead of a plain
    '500 Internal Server Error'. In production this stays silent."""
    tb = traceback.format_exc()
    logger.exception(f"Unhandled exception on {request.method} {request.url.path}")
    if settings.DEBUG:
        return JSONResponse(
            status_code=500,
            content={
                "detail": {
                    "code": "internal_server_error",
                    "message": str(exc),
                    "traceback": tb,
                }
            },
        )
    return JSONResponse(
        status_code=500,
        content={"detail": {"code": "internal_server_error", "message": "Internal server error"}},
    )


@app.on_event("startup")
def sync_admin_permissions():
    try:
        from app.db.session import SessionLocal
        from app.models.auth import Role, Permission, RolePermission
        db = SessionLocal()
        admin_role = db.query(Role).filter(Role.code == "admin").first()
        if admin_role:
            perms = db.query(Permission).all()
            existing_perm_ids = {rp.permission_id for rp in admin_role.permissions}
            for p in perms:
                if p.id not in existing_perm_ids:
                    db.add(RolePermission(role_id=admin_role.id, permission_id=p.id))
            db.commit()
        db.close()
    except Exception as e:
        logger.warning(f"Could not auto-sync admin permissions: {e}")


@app.get("/health", tags=["system"])
def health():
    return {"status": "ok", "app": settings.APP_NAME, "environment": settings.ENVIRONMENT}

app.include_router(api_router, prefix=settings.API_V1_PREFIX)

# ============================================================
# ANGULAR FRONTEND
# ============================================================

front_dir = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "front"
)

front_root = Path(front_dir).resolve()
index_file = front_root / "index.html"

print(f"Frontend directory: {front_root}")
print(f"Frontend exists: {front_root.is_dir()}")
print(f"Index exists: {index_file.is_file()}")


@app.get("/{catchall:path}")
async def serve_frontend(catchall: str):
    """
    Serve Angular static files.

    Examples:
        /main.js          -> actual JS file
        /polyfills.js     -> actual JS file
        /styles.css       -> actual CSS file
        /assets/logo.png  -> actual asset
        /dashboard       -> index.html
        /login            -> index.html
    """

    try:
        # Resolve requested path safely
        requested_path = (front_root / catchall).resolve()

        # Prevent directory traversal
        requested_path.relative_to(front_root)

    except ValueError:
        return JSONResponse(
            status_code=400,
            content={"error": "Invalid path"}
        )

    # --------------------------------------------------------
    # Serve actual Angular file
    # --------------------------------------------------------

    if requested_path.is_file():
        return FileResponse(requested_path)

    # --------------------------------------------------------
    # Angular SPA fallback
    # --------------------------------------------------------

    if index_file.is_file():
        return FileResponse(index_file)

    return JSONResponse(
        status_code=404,
        content={"error": "Frontend not found"}
    )
