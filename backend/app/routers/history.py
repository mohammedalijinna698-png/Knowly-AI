import uuid
from datetime import datetime, timezone
from typing import List, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models import Conversation, Document, Message, User
from app.schemas import (
    ConversationCreateRequest,
    ConversationDetailResponse,
    ConversationListResponse,
    ConversationSummaryOut,
    ConversationUpdateRequest,
    DeleteConversationResponse,
    MessageEditResponse,
    MessageOut,
    MessageUpdateRequest,
)
from app.services.activity_service import record_activity
from app.services.ai_provider import (
    AIProviderError,
    AIProviderNotConfiguredError,
    InvalidModelSelectionError,
)
from app.services.export_service import (
    format_conversation_as_pdf,
    format_conversation_as_txt,
    sanitize_export_filename,
)
from app.services.rag_service import generate_rag_answer_detailed
from app.utils.rate_limit import rate_limit
from app.utils.security import get_current_user

router = APIRouter(prefix="/api/history", tags=["Chat History"])

history_rate_limit = rate_limit("history", lambda: settings.rate_limit_default_per_min)


def _get_owned_conversation(
    conversation_id: str,
    current_user: User,
    db: Session,
) -> Conversation:
    try:
        parsed_id = str(uuid.UUID(conversation_id))
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid conversation_id format (expected UUID).",
        ) from exc

    conv = db.query(Conversation).filter(Conversation.id == parsed_id).first()
    if not conv:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Conversation '{parsed_id}' was not found.",
        )
    if conv.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to access this conversation.",
        )
    return conv


def _validate_optional_owned_doc(
    document_id: Optional[str], current_user: User, db: Session
) -> Optional[Document]:
    if not document_id:
        return None
    try:
        parsed_id = str(uuid.UUID(document_id))
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid document_id format (expected UUID).",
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
            detail="You do not have permission to scope conversations to this document.",
        )
    return doc


def _serialize_conversation_summary(
    conv: Conversation, messages: List[Message]
) -> ConversationSummaryOut:
    doc_name = conv.document.original_filename if conv.document else "All Documents"
    last_preview = None
    if messages:
        content = messages[-1].content.strip()
        last_preview = f"{content[:157]}..." if len(content) > 160 else content

    return ConversationSummaryOut(
        id=conv.id,
        title=conv.title,
        document_id=conv.document_id,
        document_name=doc_name,
        starred=conv.starred,
        pinned=conv.pinned,
        folder=conv.folder,
        category=conv.category or "General",
        message_count=len(messages),
        last_message_preview=last_preview,
        created_at=conv.created_at,
        updated_at=conv.updated_at,
    )


@router.get(
    "/conversations",
    response_model=ConversationListResponse,
    summary="List authenticated user's saved conversations with search, pin, folder, and category filters",
    dependencies=[Depends(history_rate_limit)],
)
def list_conversations(
    search: Optional[str] = Query(default=None),
    starred: Optional[bool] = Query(default=None),
    pinned: Optional[bool] = Query(default=None),
    folder: Optional[str] = Query(default=None),
    category: Optional[str] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    all_user_convs = (
        db.query(Conversation)
        .filter(Conversation.user_id == current_user.id)
        .order_by(desc(Conversation.pinned), desc(Conversation.updated_at))
        .all()
    )

    folder_set = sorted({c.folder for c in all_user_convs if c.folder})
    category_set = sorted({c.category or "General" for c in all_user_convs})

    q_lower = search.strip().lower() if search and search.strip() else None
    folder_filter = folder.strip() if folder and folder.strip() else None
    category_filter = category.strip() if category and category.strip() else None

    items = []
    for conv in all_user_convs:
        if starred is not None and conv.starred != starred:
            continue
        if pinned is not None and conv.pinned != pinned:
            continue
        if folder_filter:
            if folder_filter == "__unfiled__":
                if conv.folder:
                    continue
            elif (conv.folder or "") != folder_filter:
                continue
        if category_filter and (conv.category or "General") != category_filter:
            continue

        doc_name = conv.document.original_filename if conv.document else "All Documents"
        messages = (
            db.query(Message)
            .filter(Message.conversation_id == conv.id)
            .order_by(Message.created_at.asc())
            .all()
        )
        if q_lower:
            in_title = q_lower in conv.title.lower()
            in_doc = q_lower in doc_name.lower()
            in_folder = q_lower in (conv.folder or "").lower()
            in_cat = q_lower in (conv.category or "").lower()
            in_msgs = any(q_lower in m.content.lower() for m in messages)
            if not (in_title or in_doc or in_folder or in_cat or in_msgs):
                continue

        items.append(_serialize_conversation_summary(conv, messages))

    return ConversationListResponse(
        total=len(items),
        conversations=items,
        folders=folder_set,
        categories=category_set,
    )


@router.post(
    "/conversations",
    response_model=ConversationSummaryOut,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new conversation thread",
    dependencies=[Depends(history_rate_limit)],
)
def create_conversation(
    payload: ConversationCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = _validate_optional_owned_doc(payload.document_id, current_user, db)
    title = (
        payload.title.strip()
        if payload.title and payload.title.strip()
        else (f"Chat: {doc.original_filename}" if doc else "New Knowledge Chat")
    )

    conv = Conversation(
        user_id=current_user.id,
        document_id=doc.id if doc else None,
        title=title[:200],
        pinned=payload.pinned,
        folder=payload.folder.strip() if payload.folder and payload.folder.strip() else None,
        category=(payload.category or "General").strip() or "General",
    )
    db.add(conv)
    db.commit()
    db.refresh(conv)

    return _serialize_conversation_summary(conv, [])


@router.get(
    "/conversations/{conversation_id}",
    response_model=ConversationDetailResponse,
    summary="Get a saved conversation and all its messages",
    dependencies=[Depends(history_rate_limit)],
)
def get_conversation_detail(
    conversation_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conv = _get_owned_conversation(conversation_id, current_user, db)
    messages = (
        db.query(Message)
        .filter(Message.conversation_id == conv.id)
        .order_by(Message.created_at.asc())
        .all()
    )
    doc_name = conv.document.original_filename if conv.document else "All Documents"

    return ConversationDetailResponse(
        id=conv.id,
        title=conv.title,
        document_id=conv.document_id,
        document_name=doc_name,
        starred=conv.starred,
        pinned=conv.pinned,
        folder=conv.folder,
        category=conv.category or "General",
        created_at=conv.created_at,
        updated_at=conv.updated_at,
        messages=[MessageOut.model_validate(m) for m in messages],
    )


@router.patch(
    "/conversations/{conversation_id}",
    response_model=ConversationSummaryOut,
    summary="Rename, pin, star, organize folder/category, or update document scope",
    dependencies=[Depends(history_rate_limit)],
)
def update_conversation(
    conversation_id: str,
    payload: ConversationUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conv = _get_owned_conversation(conversation_id, current_user, db)
    fields_set = payload.model_fields_set

    if "title" in fields_set and payload.title is not None:
        conv.title = payload.title
    if "starred" in fields_set and payload.starred is not None:
        conv.starred = payload.starred
    if "pinned" in fields_set and payload.pinned is not None:
        conv.pinned = payload.pinned
    if "folder" in fields_set:
        conv.folder = payload.folder
    if "category" in fields_set and payload.category is not None:
        conv.category = payload.category
    if "document_id" in fields_set:
        if payload.document_id:
            doc = _validate_optional_owned_doc(payload.document_id, current_user, db)
            conv.document_id = doc.id if doc else None
        else:
            conv.document_id = None

    conv.updated_at = datetime.now(timezone.utc)
    db.add(conv)
    db.commit()
    db.refresh(conv)

    messages = (
        db.query(Message)
        .filter(Message.conversation_id == conv.id)
        .order_by(Message.created_at.asc())
        .all()
    )
    return _serialize_conversation_summary(conv, messages)


@router.patch(
    "/conversations/{conversation_id}/messages/{message_id}",
    response_model=MessageEditResponse,
    summary="Edit a message in a conversation and optionally regenerate subsequent AI reply",
    dependencies=[Depends(history_rate_limit)],
)
async def edit_conversation_message(
    conversation_id: str,
    message_id: str,
    payload: MessageUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conv = _get_owned_conversation(conversation_id, current_user, db)
    try:
        parsed_msg_id = str(uuid.UUID(message_id))
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid message_id format (expected UUID).",
        ) from exc

    all_messages = (
        db.query(Message)
        .filter(Message.conversation_id == conv.id)
        .order_by(Message.created_at.asc())
        .all()
    )
    target_idx = next(
        (idx for idx, m in enumerate(all_messages) if m.id == parsed_msg_id),
        -1,
    )
    if target_idx == -1:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Message '{parsed_msg_id}' was not found in this conversation.",
        )

    target_msg = all_messages[target_idx]
    now = datetime.now(timezone.utc)
    target_msg.content = payload.content
    target_msg.edited_at = now
    db.add(target_msg)

    truncated_count = 0
    assistant_msg: Optional[Message] = None
    provider_used: Optional[str] = None
    fallback_used = False

    if payload.regenerate_after and target_msg.role == "user":
        trailing_messages = all_messages[target_idx + 1 :]
        prior_history = all_messages[:target_idx]

        try:
            rag_result = await generate_rag_answer_detailed(
                db=db,
                user_id=current_user.id,
                question=target_msg.content,
                history_messages=prior_history,
                document_id=conv.document_id,
                provider=payload.provider,
                model=payload.model,
                prompt_id=payload.prompt_id,
                system_prompt=payload.system_prompt,
                temperature=payload.temperature,
                allow_extractive_fallback=payload.allow_extractive_fallback,
            )
        except InvalidModelSelectionError as exc:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
            ) from exc
        except AIProviderNotConfiguredError as exc:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)
            ) from exc
        except AIProviderError as exc:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)
            ) from exc

        for old_msg in trailing_messages:
            db.delete(old_msg)
            truncated_count += 1

        assistant_msg = Message(
            conversation_id=conv.id,
            role="assistant",
            content=rag_result.answer_text,
            sources=rag_result.sources,
            model_used=rag_result.model_used,
            created_at=datetime.now(timezone.utc),
        )
        db.add(assistant_msg)
        provider_used = rag_result.provider_used
        fallback_used = rag_result.fallback_used

    conv.updated_at = datetime.now(timezone.utc)
    db.add(conv)
    record_activity(
        db=db,
        user_id=current_user.id,
        action_type="chat",
        title=f"Edited message in {conv.title}",
        metadata={
            "conversation_id": conv.id,
            "message_id": target_msg.id,
            "regenerated": bool(assistant_msg),
        },
    )
    db.commit()
    db.refresh(target_msg)
    if assistant_msg is not None:
        db.refresh(assistant_msg)

    return MessageEditResponse(
        conversation_id=conv.id,
        edited_message=MessageOut.model_validate(target_msg),
        assistant_message=(
            MessageOut.model_validate(assistant_msg)
            if assistant_msg is not None
            else None
        ),
        truncated_count=truncated_count,
        provider_used=provider_used,
        fallback_used=fallback_used,
    )


@router.get(
    "/conversations/{conversation_id}/export",
    summary="Export a saved conversation as TXT or PDF",
    dependencies=[Depends(history_rate_limit)],
)
def export_conversation(
    conversation_id: str,
    format: Literal["txt", "pdf"] = Query(default="txt"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conv = _get_owned_conversation(conversation_id, current_user, db)
    messages = (
        db.query(Message)
        .filter(Message.conversation_id == conv.id)
        .order_by(Message.created_at.asc())
        .all()
    )
    doc_name = conv.document.original_filename if conv.document else "All Documents"
    filename = sanitize_export_filename(conv.title, format)

    if format == "pdf":
        pdf_bytes = format_conversation_as_pdf(conv, messages, doc_name)
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    txt_content = format_conversation_as_txt(conv, messages, doc_name)
    return Response(
        content=txt_content,
        media_type="text/plain; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post(
    "/conversations/{conversation_id}/clear",
    response_model=ConversationDetailResponse,
    summary="Clear all messages inside a conversation while keeping the thread",
    dependencies=[Depends(history_rate_limit)],
)
def clear_conversation_messages(
    conversation_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conv = _get_owned_conversation(conversation_id, current_user, db)
    db.query(Message).filter(Message.conversation_id == conv.id).delete()
    conv.updated_at = datetime.now(timezone.utc)
    db.add(conv)
    record_activity(
        db=db,
        user_id=current_user.id,
        action_type="chat",
        title=f"Cleared messages in {conv.title}",
        metadata={"conversation_id": conv.id},
    )
    db.commit()
    db.refresh(conv)
    doc_name = conv.document.original_filename if conv.document else "All Documents"

    return ConversationDetailResponse(
        id=conv.id,
        title=conv.title,
        document_id=conv.document_id,
        document_name=doc_name,
        starred=conv.starred,
        pinned=conv.pinned,
        folder=conv.folder,
        category=conv.category or "General",
        created_at=conv.created_at,
        updated_at=conv.updated_at,
        messages=[],
    )


@router.delete(
    "/conversations/{conversation_id}",
    response_model=DeleteConversationResponse,
    summary="Delete a conversation and all its messages",
    dependencies=[Depends(history_rate_limit)],
)
def delete_conversation(
    conversation_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conv = _get_owned_conversation(conversation_id, current_user, db)
    conv_id = conv.id
    conv_title = conv.title

    db.delete(conv)
    record_activity(
        db=db,
        user_id=current_user.id,
        action_type="delete",
        title=f"Deleted conversation: {conv_title}",
        metadata={"conversation_id": conv_id},
    )
    db.commit()

    return DeleteConversationResponse(
        deleted=True,
        id=conv_id,
        message="Conversation deleted successfully.",
    )
