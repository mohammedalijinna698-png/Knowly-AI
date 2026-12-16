from datetime import datetime, timezone

from fastapi import APIRouter, status
from fastapi.responses import JSONResponse

from app.config import settings
from app.database import check_db_connection, engine
from app.schemas import HealthResponse

router = APIRouter(prefix="/api", tags=["Health"])


@router.get(
    "/health",
    response_model=HealthResponse,
    summary="Health check endpoint",
)
def health_check():
    db_ok, db_error = check_db_connection()
    backend_name = engine.dialect.name
    payload = HealthResponse(
        status="ok" if db_ok else "degraded",
        service=settings.app_name,
        environment=settings.app_env,
        database="connected" if db_ok else "disconnected",
        database_backend=backend_name,
        detail=None if db_ok else f"Database check failed ({db_error})",
        timestamp=datetime.now(timezone.utc),
    )

    if not db_ok:
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content=payload.model_dump(mode="json"),
        )

    return payload
