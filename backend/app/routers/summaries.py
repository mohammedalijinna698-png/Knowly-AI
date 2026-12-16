import uuid
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import desc
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models import Document, Summary, User
from app.schemas import (
    DeleteSummaryResponse,
    SummaryGenerateRequest,
    SummaryListResponse,
    SummaryOut,
)
from app.services.activity_service import record_activity
from app.services.ai_provider import AIProviderError, AIProviderNotConfiguredError
from app.services.summarizer_service import generate_or_get_summary
from app.utils.rate_limit import rate_limit
from app.utils.security import get_current_user

router = APIRouter(prefix="/api/summaries", tags=["AI Summarizer"])

summary_ai_limit = rate_limit("summaries-ai", lambda: settings.rate_limit_ai_per_min)
default_limit = rate_limit("summaries", lambda: settings.rate_limit_default_per_min)


def _to_summary_out(summary: Summary, doc_name: Optional[str], from_cache: bool = False) -> SummaryOut:
    return SummaryOut(
        id=summary.id,
        document_id=summary.document_id,
        document_name=doc_name,
        summary_type=summary.summary_type,
        summary_text=summary.summary_text,
        key_points=summary.key_points or [],
        important_definitions=summary.important_definitions or [],
        chapter_summaries=summary.chapter_summaries or [],
        model_used=summary.model_used,
        from_cache=from_cache,
        created_at=summary.created_at,
        updated_at=summary.updated_at,
    )


@router.post(
    "",
    response_model=SummaryOut,
    status_code=status.HTTP_201_CREATED,
    summary="Generate or retrieve a saved AI summary for a document",
    dependencies=[Depends(summary_ai_limit)],
)
async def create_or_regenerate_summary(
    payload: SummaryGenerateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        doc_id = str(uuid.UUID(payload.document_id))
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid document_id format (expected UUID).",
        ) from exc

    doc = db.query(Document).filter(Document.id == doc_id).first()
    if not doc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Document '{doc_id}' was not found.",
        )
    if doc.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to summarize this document.",
        )

    try:
        summary, from_cache = await generate_or_get_summary(
            db=db,
            user_id=current_user.id,
            document=doc,
            summary_type=payload.summary_type,
            regenerate=payload.regenerate,
        )
        if not from_cache:
            record_activity(
                db=db,
                user_id=current_user.id,
                action_type="summary",
                title=(
                    f"{'Regenerated' if payload.regenerate else 'Generated'} "
                    f"{payload.summary_type} summary for {doc.original_filename}"
                ),
                metadata={
                    "summary_id": summary.id,
                    "document_id": doc.id,
                    "summary_type": payload.summary_type,
                },
            )
        db.commit()
        db.refresh(summary)
    except AIProviderNotConfiguredError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    except AIProviderError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(exc),
        ) from exc
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to save summary to PostgreSQL.",
        ) from exc

    return _to_summary_out(summary, doc.original_filename, from_cache=from_cache)


@router.get(
    "",
    response_model=SummaryListResponse,
    summary="List saved summaries for the authenticated user",
    dependencies=[Depends(default_limit)],
)
def list_summaries(
    document_id: Optional[str] = Query(default=None),
    summary_type: Optional[str] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = (
        db.query(Summary, Document.original_filename)
        .join(Document, Summary.document_id == Document.id)
        .filter(Summary.user_id == current_user.id)
    )

    if document_id:
        try:
            parsed_doc_id = str(uuid.UUID(document_id))
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid document_id format (expected UUID).",
            ) from exc
        query = query.filter(Summary.document_id == parsed_doc_id)

    if summary_type:
        normalized = summary_type.strip().lower()
        if normalized not in {"short", "medium", "detailed"}:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="summary_type must be one of: short, medium, detailed.",
            )
        query = query.filter(Summary.summary_type == normalized)

    rows = query.order_by(desc(Summary.updated_at)).all()
    items = [_to_summary_out(summary, doc_name, from_cache=True) for summary, doc_name in rows]
    return SummaryListResponse(total=len(items), summaries=items)


@router.get(
    "/{summary_id}",
    response_model=SummaryOut,
    summary="Get a saved summary by ID",
    dependencies=[Depends(default_limit)],
)
def get_summary(
    summary_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        parsed_id = str(uuid.UUID(summary_id))
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid summary_id format (expected UUID).",
        ) from exc

    row = (
        db.query(Summary, Document.original_filename)
        .join(Document, Summary.document_id == Document.id)
        .filter(Summary.id == parsed_id)
        .first()
    )
    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Summary '{parsed_id}' was not found.",
        )
    summary, doc_name = row
    if summary.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to access this summary.",
        )
    return _to_summary_out(summary, doc_name, from_cache=True)


@router.delete(
    "/{summary_id}",
    response_model=DeleteSummaryResponse,
    summary="Delete a saved summary by ID",
    dependencies=[Depends(default_limit)],
)
def delete_summary(
    summary_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        parsed_id = str(uuid.UUID(summary_id))
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid summary_id format (expected UUID).",
        ) from exc

    summary = db.query(Summary).filter(Summary.id == parsed_id).first()
    if not summary:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Summary '{parsed_id}' was not found.",
        )
    if summary.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to delete this summary.",
        )

    db.delete(summary)
    db.commit()
    return DeleteSummaryResponse(
        deleted=True,
        id=parsed_id,
        message="Summary deleted successfully.",
    )
