import logging
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError

from app.config import settings
from app.database import SessionLocal, engine, init_database
from app.models import SystemErrorLog
from app.routers import (
    admin,
    agents,
    auth,
    billing,
    chat,
    dashboard,
    documents,
    health,
    history,
    memory,
    multimodal,
    productivity,
    prompts,
    research,
    search,
    summaries,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger("knowly_ai")

OPENAPI_TAGS = [
    {"name": "Health", "description": "API and PostgreSQL connectivity diagnostics."},
    {
        "name": "Authentication",
        "description": "JWT registration, login, session inspection, profile updates, and logout revocation.",
    },
    {
        "name": "Documents",
        "description": "PDF, DOCX, and TXT upload, text/page extraction, chunking, pgvector indexing, and ownership-protected management.",
    },
    {
        "name": "AI Chat",
        "description": "Retrieval-Augmented Generation (RAG) Q&A, multi-model selection, streaming, regeneration, and conversation context.",
    },
    {
        "name": "Prompts",
        "description": "Built-in system prompt presets and user-owned reusable prompt templates.",
    },
    {
        "name": "AI Summarizer",
        "description": "Short, medium, and detailed summaries with key points, definitions, chapter summaries, and persistence.",
    },
    {
        "name": "Chat History",
        "description": "Manage, rename, star, search, and delete user-owned conversations and messages.",
    },
    {
        "name": "Dashboard",
        "description": "Database-driven analytics for documents, questions asked, summaries, storage, and activity logs.",
    },
    {
        "name": "Search",
        "description": "Hybrid keyword, content, and vector similarity search scoped to the authenticated user.",
    },
]


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings.upload_path.mkdir(parents=True, exist_ok=True)
    try:
        init_database(engine)
        logger.info("Database initialized (%s).", engine.dialect.name)
    except SQLAlchemyError as exc:
        logger.warning(
            "Database initialization skipped at startup (%s). Verify DATABASE_URL.",
            exc.__class__.__name__,
        )
    yield


app = FastAPI(
    title=settings.app_name,
    version="1.0.0",
    description=(
        "Production backend API for Knowly AI: JWT authentication, PostgreSQL + pgvector "
        "document ingestion, RAG Q&A, structured AI summarization, chat history, search, and analytics."
    ),
    openapi_tags=OPENAPI_TAGS,
    lifespan=lifespan,
)

class RequestLoggingMiddleware:
    """Lightweight pure-ASGI request logger (avoids BaseHTTPMiddleware stream buffering)."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        start = time.perf_counter()
        status_code = 500

        async def send_wrapper(message):
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = message["status"]
                headers = list(message.get("headers") or [])
                headers.extend(
                    [
                        (b"x-content-type-options", b"nosniff"),
                        (b"x-frame-options", b"DENY"),
                        (b"referrer-policy", b"strict-origin-when-cross-origin"),
                    ]
                )
                message["headers"] = headers
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        finally:
            elapsed_ms = (time.perf_counter() - start) * 1000
            logger.info(
                "%s %s -> %s (%.1f ms)",
                scope.get("method", ""),
                scope.get("path", ""),
                status_code,
                elapsed_ms,
            )


# Register logging first and CORSMiddleware last so CORS sits outermost around app middlewares.
app.add_middleware(RequestLoggingMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)


def _cors_headers_for_request(request: Request) -> dict[str, str]:
    """Ensure CORS headers are preserved even on unhandled 500 ServerErrorMiddleware responses."""
    origin = (request.headers.get("origin") or "").strip().rstrip("/")
    if not origin:
        return {}
    if origin in settings.cors_origin_list:
        return {
            "Access-Control-Allow-Origin": origin,
            "Access-Control-Allow-Credentials": "true",
            "Vary": "Origin",
        }
    return {}


@app.exception_handler(HTTPException)
async def http_exception_handler(_request: Request, exc: HTTPException):
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "detail": str(exc.detail),
            "error_code": f"HTTP_{exc.status_code}",
        },
        headers=exc.headers,
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(
    _request: Request, exc: RequestValidationError
):
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        content={
            "detail": "Request validation failed.",
            "error_code": "VALIDATION_ERROR",
            "errors": jsonable_encoder(exc.errors()),
        },
    )


@app.exception_handler(SQLAlchemyError)
async def sqlalchemy_exception_handler(_request: Request, exc: SQLAlchemyError):
    logger.error("Database error: %s", exc.__class__.__name__)
    return JSONResponse(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        content={
            "detail": "Database service error. Verify the database connection and migrations.",
            "error_code": "DATABASE_ERROR",
        },
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    logger.exception("Unhandled error on %s %s: %s", request.method, request.url.path, exc)
    try:
        with SessionLocal() as err_db:
            err_db.add(
                SystemErrorLog(
                    endpoint=request.url.path[:255],
                    method=request.method[:16],
                    status_code=500,
                    error_type=exc.__class__.__name__,
                    message=str(exc)[:1000],
                )
            )
            err_db.commit()
    except Exception:
        pass
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={
            "detail": "An unexpected internal error occurred.",
            "error_code": "INTERNAL_SERVER_ERROR",
        },
        headers=_cors_headers_for_request(request),
    )


app.include_router(health.router)
app.include_router(auth.router)
app.include_router(documents.router)
app.include_router(chat.router)
app.include_router(summaries.router)
app.include_router(history.router)
app.include_router(dashboard.router)
app.include_router(search.router)
app.include_router(prompts.router)
app.include_router(multimodal.router)
app.include_router(research.router)
app.include_router(productivity.router)
app.include_router(memory.router)
app.include_router(agents.router)
app.include_router(billing.router)
app.include_router(admin.router)


@app.get("/", include_in_schema=False)
def root_status():
    return {
        "status": "ok",
        "service": settings.app_name,
        "docs": "/docs",
        "health": "/api/health",
    }
