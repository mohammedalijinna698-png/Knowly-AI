from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models import User
from app.schemas import ProductivityRequest, ProductivityResponse
from app.services.activity_service import record_activity
from app.services.billing_service import enforce_token_quota, record_token_usage
from app.services.context_service import estimate_tokens
from app.services.productivity_service import run_productivity_tool
from app.utils.rate_limit import rate_limit
from app.utils.security import get_current_user

router = APIRouter(prefix="/api/productivity", tags=["AI Productivity Tools"])

prod_rate_limit = rate_limit("productivity", lambda: settings.rate_limit_ai_per_min)


@router.get("/tools", summary="List supported AI productivity tool descriptors")
def list_productivity_tools(_current_user: User = Depends(get_current_user)):
    return {
        "tools": [
            {"id": "coding", "label": "AI Coding Assistant", "description": "Generate, debug, and explain clean code."},
            {"id": "writing", "label": "AI Writing Assistant", "description": "Draft articles, reports, and structured copy."},
            {"id": "email", "label": "AI Email Generator", "description": "Compose polished emails with clear subject lines."},
            {"id": "presentation", "label": "AI Presentation Generator", "description": "Build slide-by-slide outlines & speaker notes."},
            {"id": "notes", "label": "AI Notes Generator", "description": "Turn documents or raw text into concise notes."},
            {"id": "translator", "label": "AI Translator", "description": "Translate text across languages cleanly."},
            {"id": "grammar", "label": "AI Grammar Checker", "description": "Fix grammar, clarity, and style with notes."},
            {"id": "study", "label": "AI Study Assistant", "description": "Create flashcards, quizzes, and concept guides."},
        ]
    }


@router.post(
    "/generate",
    response_model=ProductivityResponse,
    summary="Execute any of the 8 AI productivity tools",
    dependencies=[Depends(prod_rate_limit)],
)
async def execute_productivity_tool(
    payload: ProductivityRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    enforce_token_quota(db, current_user)
    result = await run_productivity_tool(
        db=db,
        user_id=current_user.id,
        tool=payload.tool,
        prompt=payload.prompt,
        target_language=payload.target_language,
        tone=payload.tone,
        programming_language=payload.programming_language,
        document_id=payload.document_id or None,
        allow_extractive_fallback=payload.allow_extractive_fallback,
    )
    record_token_usage(
        db=db,
        user=current_user,
        endpoint=f"/api/productivity/{payload.tool}",
        provider="productivity",
        model=result.get("model_used") or "local",
        prompt_tokens=estimate_tokens(payload.prompt),
        completion_tokens=estimate_tokens(result["output"]),
    )
    record_activity(
        db=db,
        user_id=current_user.id,
        action_type="productivity",
        title=f"Used AI {payload.tool.title()} Assistant",
    )
    db.commit()
    return ProductivityResponse(**result)
