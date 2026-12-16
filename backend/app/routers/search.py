from datetime import datetime, time, timezone
from typing import Dict, List, Literal, Optional, Tuple

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models import Document, DocumentChunk, User
from app.schemas import SearchHit, SearchResponse
from app.services.ai_provider import AIProviderError, AIProviderNotConfiguredError
from app.services.rag_service import retrieve_relevant_chunks
from app.utils.rate_limit import rate_limit
from app.utils.security import get_current_user

router = APIRouter(prefix="/api/search", tags=["Search"])

search_rate_limit = rate_limit("search", lambda: settings.rate_limit_ai_per_min)


def _parse_date(raw: Optional[str], end_of_day: bool) -> Optional[datetime]:
    if not raw or not raw.strip():
        return None
    cleaned = raw.strip()
    try:
        if len(cleaned) == 10:
            d = datetime.strptime(cleaned, "%Y-%m-%d").date()
            return datetime.combine(d, time.max if end_of_day else time.min, tzinfo=timezone.utc)
        dt = datetime.fromisoformat(cleaned.replace("Z", "+00:00"))
        return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid date format '{raw}'. Expected YYYY-MM-DD or ISO-8601.",
        ) from exc


@router.get(
    "",
    response_model=SearchResponse,
    summary="Search user documents by filename, content, and vector similarity",
    dependencies=[Depends(search_rate_limit)],
)
async def search_documents(
    q: str = Query(..., min_length=1, max_length=500, description="Search query"),
    file_type: Optional[str] = Query(default=None, description="PDF, DOCX, XLSX, CSV, or TXT"),
    date_from: Optional[str] = Query(default=None, description="YYYY-MM-DD"),
    date_to: Optional[str] = Query(default=None, description="YYYY-MM-DD"),
    mode: Literal["hybrid", "keyword", "semantic"] = Query(default="hybrid"),
    limit: int = Query(default=10, ge=1, le=50),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query_text = q.strip()
    if not query_text:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Search query 'q' cannot be empty.",
        )

    normalized_type: Optional[str] = None
    if file_type:
        normalized_type = file_type.strip().upper()
        if normalized_type not in {"PDF", "DOCX", "XLSX", "CSV", "TXT"}:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="file_type filter must be one of: PDF, DOCX, XLSX, CSV, TXT.",
            )

    start_dt = _parse_date(date_from, end_of_day=False)
    end_dt = _parse_date(date_to, end_of_day=True)

    hits: List[SearchHit] = []
    seen_keys: set[Tuple[str, Optional[str], str]] = set()

    if mode in {"hybrid", "keyword"}:
        pattern = f"%{query_text}%"

        # 1. Filename & category matches
        doc_query = db.query(Document).filter(
            Document.user_id == current_user.id,
            Document.original_filename.ilike(pattern) | Document.category.ilike(pattern),
        )
        if normalized_type:
            doc_query = doc_query.filter(Document.file_type == normalized_type)
        if start_dt:
            doc_query = doc_query.filter(Document.uploaded_at >= start_dt)
        if end_dt:
            doc_query = doc_query.filter(Document.uploaded_at <= end_dt)

        for doc in doc_query.limit(limit).all():
            key = (doc.id, None, "filename")
            if key not in seen_keys:
                seen_keys.add(key)
                hits.append(
                    SearchHit(
                        document_id=doc.id,
                        document_name=doc.original_filename,
                        file_type=doc.file_type,
                        uploaded_at=doc.uploaded_at,
                        match_type="filename",
                        page_number=None,
                        section_title=None,
                        chunk_id=None,
                        snippet=f"Matched filename '{doc.original_filename}' (category: {doc.category})",
                        score=0.95,
                    )
                )

        # 2. Content keyword matches in DocumentChunks
        chunk_query = (
            db.query(DocumentChunk, Document)
            .join(Document, DocumentChunk.document_id == Document.id)
            .filter(
                DocumentChunk.user_id == current_user.id,
                Document.user_id == current_user.id,
                DocumentChunk.content.ilike(pattern),
            )
        )
        if normalized_type:
            chunk_query = chunk_query.filter(Document.file_type == normalized_type)
        if start_dt:
            chunk_query = chunk_query.filter(Document.uploaded_at >= start_dt)
        if end_dt:
            chunk_query = chunk_query.filter(Document.uploaded_at <= end_dt)

        for chunk, doc in chunk_query.limit(limit).all():
            snippet = chunk.content.strip()
            if len(snippet) > 240:
                snippet = f"{snippet[:237].rstrip()}..."
            key = (doc.id, chunk.id, "content")
            if key not in seen_keys:
                seen_keys.add(key)
                hits.append(
                    SearchHit(
                        document_id=doc.id,
                        document_name=doc.original_filename,
                        file_type=doc.file_type,
                        uploaded_at=doc.uploaded_at,
                        match_type="content",
                        page_number=chunk.page_number,
                        section_title=chunk.section_title,
                        chunk_id=chunk.id,
                        snippet=snippet,
                        score=0.85,
                    )
                )

    if mode in {"hybrid", "semantic"}:
        try:
            semantic_hits = await retrieve_relevant_chunks(
                db=db,
                user_id=current_user.id,
                query_text=query_text,
                top_k=limit,
            )
            for item in semantic_hits:
                doc = item.document
                if normalized_type and doc.file_type != normalized_type:
                    continue
                if start_dt and doc.uploaded_at < start_dt:
                    continue
                if end_dt and doc.uploaded_at > end_dt:
                    continue
                snippet = item.chunk.content.strip()
                if len(snippet) > 240:
                    snippet = f"{snippet[:237].rstrip()}..."
                key = (doc.id, item.chunk.id, "content")
                if key in seen_keys:
                    continue
                seen_keys.add((doc.id, item.chunk.id, "semantic"))
                hits.append(
                    SearchHit(
                        document_id=doc.id,
                        document_name=doc.original_filename,
                        file_type=doc.file_type,
                        uploaded_at=doc.uploaded_at,
                        match_type="semantic",
                        page_number=item.chunk.page_number,
                        section_title=item.chunk.section_title,
                        chunk_id=item.chunk.id,
                        snippet=snippet,
                        score=round(float(item.score), 4),
                    )
                )
        except AIProviderNotConfiguredError as exc:
            if mode == "semantic":
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail=str(exc),
                ) from exc
        except AIProviderError as exc:
            if mode == "semantic":
                raise HTTPException(
                    status_code=status.HTTP_502_BAD_GATEWAY,
                    detail=str(exc),
                ) from exc

    # Deduplicate by (document_id, chunk_id) keeping highest score
    best_by_target: Dict[Tuple[str, Optional[str]], SearchHit] = {}
    for hit in hits:
        target_key = (hit.document_id, hit.chunk_id)
        existing = best_by_target.get(target_key)
        if not existing or hit.score > existing.score:
            best_by_target[target_key] = hit

    ranked = sorted(best_by_target.values(), key=lambda h: h.score, reverse=True)[:limit]
    return SearchResponse(query=query_text, mode=mode, total=len(ranked), results=ranked)
