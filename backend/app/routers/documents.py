import uuid
from datetime import datetime, time, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from sqlalchemy import desc
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models import Document, DocumentChunk, User
from app.schemas import (
    BatchUploadError,
    BatchUploadResponse,
    DeleteDocumentResponse,
    DocumentAnalysisResponse,
    DocumentChunkListResponse,
    DocumentCompareRequest,
    DocumentCompareResponse,
    DocumentListResponse,
    DocumentOut,
)
from app.services.activity_service import record_activity
from app.services.ai_provider import AIProviderError, AIProviderNotConfiguredError
from app.services.comparison_service import (
    analyze_document_record,
    compare_documents_service,
)
from app.services.document_processor import (
    DocumentExtractionError,
    process_document_record,
)
from app.utils.file_validation import (
    ALLOWED_EXTENSIONS,
    remove_uploaded_file,
    save_validated_upload,
)
from app.utils.rate_limit import rate_limit
from app.utils.security import get_current_user

router = APIRouter(prefix="/api/documents", tags=["Documents"])

ai_rate_limit = rate_limit("documents-ai", lambda: settings.rate_limit_ai_per_min)
default_rate_limit = rate_limit("documents", lambda: settings.rate_limit_default_per_min)


def _get_owned_document(
    document_id: str,
    current_user: User,
    db: Session,
) -> Document:
    try:
        parsed_id = str(uuid.UUID(document_id))
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid document ID format (expected UUID).",
        ) from exc

    doc = db.query(Document).filter(Document.id == parsed_id).first()
    if not doc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Document '{parsed_id}' was not found.",
        )

    if doc.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to access this document.",
        )
    return doc


def _parse_date_bound(raw: Optional[str], end_of_day: bool = False) -> Optional[datetime]:
    if not raw:
        return None
    cleaned = raw.strip()
    if not cleaned:
        return None
    try:
        if len(cleaned) == 10:
            parsed_date = datetime.strptime(cleaned, "%Y-%m-%d").date()
            return datetime.combine(
                parsed_date,
                time.max if end_of_day else time.min,
                tzinfo=timezone.utc,
            )
        dt = datetime.fromisoformat(cleaned.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid date format '{raw}'. Expected YYYY-MM-DD or ISO-8601 datetime.",
        ) from exc


async def _ingest_single_upload(
    file: UploadFile,
    normalized_category: str,
    current_user: User,
    db: Session,
) -> Document:
    (
        doc_id,
        original_filename,
        stored_filename,
        file_type,
        size_bytes,
        saved_path,
    ) = await save_validated_upload(file)

    doc = Document(
        id=doc_id,
        user_id=current_user.id,
        original_filename=original_filename,
        stored_filename=stored_filename,
        file_type=file_type,
        mime_type=file.content_type
        or ALLOWED_EXTENSIONS[f".{file_type.lower()}"][1],
        size_bytes=size_bytes,
        storage_path=str(saved_path),
        category=normalized_category,
        processing_status="pending",
    )

    try:
        db.add(doc)
        db.flush()
        await process_document_record(db=db, document=doc, user_id=current_user.id)
        record_activity(
            db=db,
            user_id=current_user.id,
            action_type="upload",
            title=f"Uploaded {original_filename} ({file_type})",
            metadata={
                "document_id": doc.id,
                "file_type": file_type,
                "processing_status": doc.processing_status,
                "chunk_count": doc.chunk_count,
            },
        )
        db.commit()
        db.refresh(doc)
    except DocumentExtractionError as exc:
        db.rollback()
        remove_uploaded_file(str(saved_path))
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except SQLAlchemyError as exc:
        db.rollback()
        remove_uploaded_file(str(saved_path))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to save document metadata and chunks to database.",
        ) from exc

    return doc


@router.post(
    "/upload",
    response_model=DocumentOut,
    status_code=status.HTTP_201_CREATED,
    summary="Upload and process a PDF, DOCX, XLSX, CSV, or TXT document",
    dependencies=[Depends(ai_rate_limit)],
)
async def upload_document(
    file: UploadFile = File(...),
    category: str = Form(default="Uploaded", max_length=80),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    normalized_category = category.strip() or "Uploaded"
    return await _ingest_single_upload(file, normalized_category, current_user, db)


@router.post(
    "/upload-batch",
    response_model=BatchUploadResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Upload and process multiple documents (PDF, DOCX, XLSX, CSV, TXT) in one request",
    dependencies=[Depends(ai_rate_limit)],
)
async def upload_documents_batch(
    files: List[UploadFile] = File(...),
    category: str = Form(default="Uploaded", max_length=80),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not files:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="At least one file is required.",
        )

    normalized_category = category.strip() or "Uploaded"
    uploaded: List[Document] = []
    failed: List[BatchUploadError] = []

    for item in files:
        fname = item.filename or "document"
        try:
            doc = await _ingest_single_upload(item, normalized_category, current_user, db)
            uploaded.append(doc)
        except HTTPException as exc:
            failed.append(BatchUploadError(filename=fname, detail=str(exc.detail)))

    return BatchUploadResponse(
        total_uploaded=len(uploaded),
        total_failed=len(failed),
        uploaded=[DocumentOut.model_validate(d) for d in uploaded],
        failed=failed,
    )


@router.get(
    "",
    response_model=DocumentListResponse,
    summary="List authenticated user's uploaded documents",
    dependencies=[Depends(default_rate_limit)],
)
def list_documents(
    file_type: Optional[str] = Query(default=None, description="Filter by PDF, DOCX, XLSX, CSV, or TXT"),
    processing_status: Optional[str] = Query(
        default=None, description="Filter by pending, processing, completed, or failed"
    ),
    date_from: Optional[str] = Query(default=None, description="Filter uploaded_at >= YYYY-MM-DD"),
    date_to: Optional[str] = Query(default=None, description="Filter uploaded_at <= YYYY-MM-DD"),
    search: Optional[str] = Query(default=None, description="Search by filename or category"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = db.query(Document).filter(Document.user_id == current_user.id)

    if file_type:
        normalized_type = file_type.strip().upper()
        if normalized_type not in {"PDF", "DOCX", "XLSX", "CSV", "TXT"}:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="file_type filter must be one of: PDF, DOCX, XLSX, CSV, TXT.",
            )
        query = query.filter(Document.file_type == normalized_type)

    if processing_status:
        normalized_status = processing_status.strip().lower()
        if normalized_status not in {"pending", "processing", "completed", "failed"}:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="processing_status must be one of: pending, processing, completed, failed.",
            )
        query = query.filter(Document.processing_status == normalized_status)

    start_dt = _parse_date_bound(date_from, end_of_day=False)
    if start_dt:
        query = query.filter(Document.uploaded_at >= start_dt)

    end_dt = _parse_date_bound(date_to, end_of_day=True)
    if end_dt:
        query = query.filter(Document.uploaded_at <= end_dt)

    if search and search.strip():
        pattern = f"%{search.strip()}%"
        query = query.filter(
            Document.original_filename.ilike(pattern)
            | Document.category.ilike(pattern)
        )

    rows = query.order_by(desc(Document.uploaded_at)).all()
    return DocumentListResponse(total=len(rows), documents=rows)


@router.post(
    "/compare",
    response_model=DocumentCompareResponse,
    summary="Compare 2 to 5 owned documents and extract similarities, differences, and citations",
    dependencies=[Depends(ai_rate_limit)],
)
async def compare_documents(
    payload: DocumentCompareRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    dedup_ids = list(dict.fromkeys(payload.document_ids))
    if len(dedup_ids) < 2:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Select at least 2 distinct documents to compare.",
        )

    docs = [_get_owned_document(did, current_user, db) for did in dedup_ids]
    try:
        result = await compare_documents_service(
            db=db,
            docs=docs,
            user_id=current_user.id,
            focus=payload.focus,
            allow_extractive_fallback=payload.allow_extractive_fallback,
        )
    except AIProviderNotConfiguredError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)
        ) from exc
    except AIProviderError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)
        ) from exc

    record_activity(
        db=db,
        user_id=current_user.id,
        action_type="process",
        title=f"Compared {len(docs)} documents",
        metadata={"document_ids": [d.id for d in docs]},
    )
    db.commit()
    return DocumentCompareResponse(**result)


@router.get(
    "/{document_id}/analysis",
    response_model=DocumentAnalysisResponse,
    summary="Get extracted structure, sections/sheets, token estimates, and top keywords for a document",
    dependencies=[Depends(default_rate_limit)],
)
def get_document_analysis(
    document_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = _get_owned_document(document_id, current_user, db)
    analysis = analyze_document_record(db=db, document=doc, user_id=current_user.id)
    return DocumentAnalysisResponse(**analysis)


@router.get(
    "/{document_id}",
    response_model=DocumentOut,
    summary="Get document metadata and processing status",
    dependencies=[Depends(default_rate_limit)],
)
def get_document(
    document_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return _get_owned_document(document_id, current_user, db)


@router.get(
    "/{document_id}/chunks",
    response_model=DocumentChunkListResponse,
    summary="Inspect extracted text chunks and page numbers for a document",
    dependencies=[Depends(default_rate_limit)],
)
def get_document_chunks(
    document_id: str,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = _get_owned_document(document_id, current_user, db)
    base_query = (
        db.query(DocumentChunk)
        .filter(
            DocumentChunk.document_id == doc.id,
            DocumentChunk.user_id == current_user.id,
        )
        .order_by(DocumentChunk.chunk_index.asc())
    )
    total = base_query.count()
    chunks = base_query.offset(offset).limit(limit).all()
    return DocumentChunkListResponse(document_id=doc.id, total=total, chunks=chunks)


@router.post(
    "/{document_id}/reprocess",
    response_model=DocumentOut,
    summary="Re-extract text, chunks, and embeddings for an owned document",
    dependencies=[Depends(ai_rate_limit)],
)
async def reprocess_document(
    document_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = _get_owned_document(document_id, current_user, db)
    try:
        await process_document_record(db=db, document=doc, user_id=current_user.id)
        record_activity(
            db=db,
            user_id=current_user.id,
            action_type="process",
            title=f"Reprocessed {doc.original_filename}",
            metadata={"document_id": doc.id, "processing_status": doc.processing_status},
        )
        db.commit()
        db.refresh(doc)
    except DocumentExtractionError as exc:
        doc.processing_status = "failed"
        doc.processing_error = str(exc)
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    return doc


@router.delete(
    "/{document_id}",
    response_model=DeleteDocumentResponse,
    summary="Delete a document, its chunks, summaries, and stored file",
    dependencies=[Depends(default_rate_limit)],
)
def delete_document(
    document_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = _get_owned_document(document_id, current_user, db)
    storage_path = doc.storage_path
    filename = doc.original_filename
    parsed_id = doc.id

    try:
        db.delete(doc)
        record_activity(
            db=db,
            user_id=current_user.id,
            action_type="delete",
            title=f"Removed {filename}",
            metadata={"document_id": parsed_id},
        )
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to delete document record from PostgreSQL.",
        ) from exc

    remove_uploaded_file(storage_path)
    return DeleteDocumentResponse(
        deleted=True,
        id=parsed_id,
        message=f"Document '{filename}' deleted successfully.",
    )
