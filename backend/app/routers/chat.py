import json
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models import Conversation, Document, Message, User
from app.schemas import (
    AIModelCatalogResponse,
    AIProviderStatusResponse,
    ChatAskRequest,
    ChatAskResponse,
    ChatRegenerateRequest,
    ChatRegenerateResponse,
    ConversationContextResponse,
    MessageOut,
)
from app.services.activity_service import record_activity
from app.services.ai_provider import (
    AIProviderError,
    AIProviderNotConfiguredError,
    InvalidModelSelectionError,
    get_model_catalog,
)
from app.services.billing_service import enforce_token_quota, record_token_usage
from app.services.context_service import build_conversation_context, estimate_tokens
from app.services.rag_service import (
    generate_rag_answer_detailed,
    stream_rag_answer,
)
from app.utils.rate_limit import rate_limit
from app.utils.security import get_current_user

router = APIRouter(prefix="/api/chat", tags=["AI Chat"])

chat_rate_limit = rate_limit("chat-ai", lambda: settings.rate_limit_ai_per_min)


def _format_sse(event_name: str, payload: Dict[str, Any]) -> str:
    return f"event: {event_name}\ndata: {json.dumps(payload, default=str)}\n\n"


def _validate_owned_document_id(
    document_id: str, current_user: User, db: Session
) -> Document:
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
            detail="You do not have permission to query this document.",
        )
    return doc


def _load_owned_conversation(
    conversation_id: str, current_user: User, db: Session
) -> Conversation:
    try:
        conv_id = str(uuid.UUID(conversation_id))
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid conversation_id format (expected UUID).",
        ) from exc

    conversation = db.query(Conversation).filter(Conversation.id == conv_id).first()
    if not conversation:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Conversation '{conv_id}' was not found.",
        )
    if conversation.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to access this conversation.",
        )
    return conversation


def _load_conversation_messages(
    db: Session, conversation_id: str
) -> List[Message]:
    return (
        db.query(Message)
        .filter(Message.conversation_id == conversation_id)
        .order_by(Message.created_at.asc())
        .all()
    )


def _build_temporary_history(raw_turns: List[Dict[str, str]]) -> List[Message]:
    turns: List[Message] = []
    now = datetime.now(timezone.utc)
    for item in raw_turns:
        role = str(item.get("role", "")).strip().lower()
        content = str(item.get("content", "")).strip()
        if role in {"user", "assistant"} and content:
            turns.append(
                Message(
                    id=str(uuid.uuid4()),
                    conversation_id="temp-chat",
                    role=role,
                    content=content,
                    sources=[],
                    created_at=now,
                )
            )
    return turns


def _prepare_chat_conversation(
    payload: ChatAskRequest, current_user: User, db: Session
) -> tuple[Conversation, List[Message], Optional[str], Optional[Document], bool]:
    scoped_doc: Document | None = None
    if payload.document_id:
        scoped_doc = _validate_owned_document_id(payload.document_id, current_user, db)

    if payload.temporary:
        effective_doc_id = scoped_doc.id if scoped_doc is not None else None
        temp_conv = Conversation(
            id=f"temp-{uuid.uuid4()}",
            user_id=current_user.id,
            document_id=effective_doc_id,
            title="Temporary Chat",
        )
        history_messages = _build_temporary_history(payload.temporary_history)
        return temp_conv, history_messages, effective_doc_id, scoped_doc, True

    if payload.conversation_id:
        conversation = _load_owned_conversation(payload.conversation_id, current_user, db)
        history_messages = _load_conversation_messages(db, conversation.id)
        effective_doc_id = (
            scoped_doc.id if scoped_doc is not None else conversation.document_id
        )
        if scoped_doc is not None:
            conversation.document_id = scoped_doc.id
    else:
        effective_doc_id = scoped_doc.id if scoped_doc is not None else None
        raw_title = payload.question.strip()
        title = f"{raw_title[:60]}..." if len(raw_title) > 60 else raw_title
        conversation = Conversation(
            user_id=current_user.id,
            document_id=effective_doc_id,
            title=title,
        )
        db.add(conversation)
        db.flush()
        history_messages = []

    return conversation, history_messages, effective_doc_id, scoped_doc, False


def _prepare_regenerate_target(
    conversation_id: str, current_user: User, db: Session
) -> tuple[Conversation, List[Message], int, Message, List[Message]]:
    conversation = _load_owned_conversation(conversation_id, current_user, db)
    messages = _load_conversation_messages(db, conversation.id)
    if not messages:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot regenerate a response in an empty conversation.",
        )

    last_user_idx = -1
    for idx in range(len(messages) - 1, -1, -1):
        if messages[idx].role == "user":
            last_user_idx = idx
            break

    if last_user_idx == -1:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No user prompt found to regenerate.",
        )

    return (
        conversation,
        messages,
        last_user_idx,
        messages[last_user_idx],
        messages[:last_user_idx],
    )


@router.get(
    "/status",
    response_model=AIProviderStatusResponse,
    summary="Check whether LLM and embedding providers are configured",
)
def get_ai_status(_current_user: User = Depends(get_current_user)):
    llm_provider = settings.llm_provider.strip().lower()
    emb_provider = settings.embedding_provider.strip().lower()
    llm_configured = (
        llm_provider == "ollama" or bool(settings.llm_api_key.strip())
    )
    emb_configured = (
        emb_provider == "ollama"
        or bool(settings.embedding_api_key.strip() or settings.llm_api_key.strip())
    )
    return AIProviderStatusResponse(
        llm_provider=llm_provider,
        llm_model=settings.llm_model,
        llm_configured=llm_configured,
        embedding_provider=emb_provider,
        embedding_model=settings.embedding_model,
        embedding_configured=emb_configured,
        fallback_enabled=settings.ai_fallback_enabled,
        fallback_provider=settings.ai_fallback_provider.strip().lower() or None,
        fallback_model=settings.ai_fallback_model.strip() or None,
        allow_runtime_model_selection=settings.allow_runtime_model_selection,
    )


@router.get(
    "/models",
    response_model=AIModelCatalogResponse,
    summary="List available AI providers, selectable models, and fallback configuration",
)
def list_ai_models(_current_user: User = Depends(get_current_user)):
    catalog = get_model_catalog()
    return AIModelCatalogResponse(**catalog)


@router.get(
    "/conversations/{conversation_id}/context",
    response_model=ConversationContextResponse,
    summary="Inspect bounded conversation context window and estimated token usage",
)
def get_conversation_context_window(
    conversation_id: str,
    max_history_messages: Optional[int] = Query(default=None, ge=0, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conversation = _load_owned_conversation(conversation_id, current_user, db)
    messages = _load_conversation_messages(db, conversation.id)
    ctx_window = build_conversation_context(
        messages,
        max_messages=max_history_messages,
    )
    effective_limit = (
        max_history_messages
        if max_history_messages is not None
        else settings.rag_history_messages
    )
    return ConversationContextResponse(
        conversation_id=conversation.id,
        title=conversation.title,
        document_id=conversation.document_id,
        total_messages=ctx_window.total_messages,
        included_messages=ctx_window.included_messages,
        dropped_messages=ctx_window.dropped_messages,
        estimated_tokens=ctx_window.estimated_tokens,
        max_history_messages=effective_limit,
        max_context_chars=settings.rag_context_max_chars,
        has_summary_prefix=ctx_window.has_summary_prefix,
    )


@router.post(
    "",
    response_model=ChatAskResponse,
    summary="Ask a question using RAG over the user's documents",
    dependencies=[Depends(chat_rate_limit)],
)
async def ask_chat_question(
    payload: ChatAskRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    enforce_token_quota(db, current_user)
    conversation, history_messages, effective_doc_id, scoped_doc, is_temporary = (
        _prepare_chat_conversation(payload, current_user, db)
    )

    try:
        rag_result = await generate_rag_answer_detailed(
            db=db,
            user_id=current_user.id,
            question=payload.question,
            history_messages=history_messages,
            document_id=effective_doc_id,
            provider=payload.provider,
            model=payload.model,
            prompt_id=payload.prompt_id,
            system_prompt=payload.system_prompt,
            temperature=payload.temperature,
            max_history_messages=payload.max_history_messages,
            use_fallback=payload.use_fallback,
            allow_extractive_fallback=payload.allow_extractive_fallback,
        )
    except InvalidModelSelectionError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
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

    now = datetime.now(timezone.utc)
    user_msg = Message(
        id=str(uuid.uuid4()),
        conversation_id=conversation.id,
        role="user",
        content=payload.question,
        sources=[],
        created_at=now,
    )
    assistant_msg = Message(
        id=str(uuid.uuid4()),
        conversation_id=conversation.id,
        role="assistant",
        content=rag_result.answer_text,
        sources=rag_result.sources,
        model_used=rag_result.model_used,
        created_at=datetime.now(timezone.utc),
    )

    if not is_temporary:
        conversation.updated_at = datetime.now(timezone.utc)
        try:
            db.add(user_msg)
            db.add(assistant_msg)
            db.add(conversation)
            record_token_usage(
                db=db,
                user=current_user,
                endpoint="/api/chat",
                provider=rag_result.provider_used or "default",
                model=rag_result.model_used or "unknown",
                prompt_tokens=estimate_tokens(payload.question) + rag_result.context_tokens_estimate,
                completion_tokens=estimate_tokens(rag_result.answer_text),
            )
            scope_label = scoped_doc.original_filename if scoped_doc else "All Documents"
            record_activity(
                db=db,
                user_id=current_user.id,
                action_type="chat",
                title=f"Asked in AI Chat ({scope_label})",
                metadata={
                    "conversation_id": conversation.id,
                    "document_id": effective_doc_id,
                    "source_count": len(rag_result.sources),
                    "provider_used": rag_result.provider_used,
                    "model_used": rag_result.model_used,
                    "fallback_used": rag_result.fallback_used,
                },
            )
            db.commit()
            db.refresh(user_msg)
            db.refresh(assistant_msg)
            db.refresh(conversation)
        except SQLAlchemyError as exc:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to persist chat messages in database.",
            ) from exc

    return ChatAskResponse(
        conversation_id=conversation.id,
        conversation_title=conversation.title,
        document_id=conversation.document_id,
        user_message=MessageOut.model_validate(user_msg),
        assistant_message=MessageOut.model_validate(assistant_msg),
        provider_used=rag_result.provider_used,
        fallback_used=rag_result.fallback_used,
        fallback_reason=rag_result.fallback_reason,
        prompt_used=rag_result.prompt_used,
        context_tokens_estimate=rag_result.context_tokens_estimate,
        is_temporary=is_temporary,
    )


@router.post(
    "/stream",
    summary="Stream an AI chat response over SSE (text/event-stream)",
    dependencies=[Depends(chat_rate_limit)],
)
async def ask_chat_question_stream(
    payload: ChatAskRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conversation, history_messages, effective_doc_id, scoped_doc, is_temporary = (
        _prepare_chat_conversation(payload, current_user, db)
    )
    is_new_conversation = (not bool(payload.conversation_id)) and (not is_temporary)

    async def event_generator():
        final_event: Optional[Dict[str, Any]] = None
        try:
            async for event in stream_rag_answer(
                db=db,
                user_id=current_user.id,
                question=payload.question,
                history_messages=history_messages,
                document_id=effective_doc_id,
                provider=payload.provider,
                model=payload.model,
                prompt_id=payload.prompt_id,
                system_prompt=payload.system_prompt,
                temperature=payload.temperature,
                max_history_messages=payload.max_history_messages,
                use_fallback=payload.use_fallback,
                allow_extractive_fallback=payload.allow_extractive_fallback,
            ):
                if event["type"] == "meta":
                    yield _format_sse(
                        "meta",
                        {
                            "conversation_id": conversation.id,
                            "conversation_title": conversation.title,
                            "document_id": conversation.document_id,
                            "sources": event.get("sources", []),
                            "provider": event.get("provider"),
                            "model": event.get("model"),
                            "prompt_used": event.get("prompt_used"),
                            "context_tokens_estimate": event.get(
                                "context_tokens_estimate", 0
                            ),
                        },
                    )
                elif event["type"] == "delta":
                    yield _format_sse(
                        "delta",
                        {
                            "delta": event["delta"],
                            "provider": event.get("provider"),
                            "model": event.get("model"),
                            "fallback_used": event.get("fallback_used", False),
                        },
                    )
                elif event["type"] == "done":
                    final_event = event
        except HTTPException as exc:
            if is_new_conversation:
                db.rollback()
            yield _format_sse(
                "error",
                {"detail": str(exc.detail), "error_code": f"HTTP_{exc.status_code}"},
            )
            return
        except InvalidModelSelectionError as exc:
            if is_new_conversation:
                db.rollback()
            yield _format_sse(
                "error",
                {"detail": str(exc), "error_code": "INVALID_MODEL_SELECTION"},
            )
            return
        except AIProviderNotConfiguredError as exc:
            if is_new_conversation:
                db.rollback()
            yield _format_sse(
                "error",
                {"detail": str(exc), "error_code": "AI_NOT_CONFIGURED"},
            )
            return
        except AIProviderError as exc:
            if is_new_conversation:
                db.rollback()
            yield _format_sse(
                "error",
                {"detail": str(exc), "error_code": "AI_PROVIDER_ERROR"},
            )
            return

        if final_event is None:
            if is_new_conversation:
                db.rollback()
            yield _format_sse(
                "error",
                {"detail": "AI stream ended without generating a reply.", "error_code": "STREAM_EMPTY"},
            )
            return

        now = datetime.now(timezone.utc)
        user_msg = Message(
            id=str(uuid.uuid4()),
            conversation_id=conversation.id,
            role="user",
            content=payload.question,
            sources=[],
            created_at=now,
        )
        assistant_msg = Message(
            id=str(uuid.uuid4()),
            conversation_id=conversation.id,
            role="assistant",
            content=final_event["content"],
            sources=final_event.get("sources", []),
            model_used=final_event.get("model"),
            created_at=datetime.now(timezone.utc),
        )
        if not is_temporary:
            conversation.updated_at = datetime.now(timezone.utc)
            db.add(user_msg)
            db.add(assistant_msg)
            db.add(conversation)
            scope_label = scoped_doc.original_filename if scoped_doc else "All Documents"
            record_activity(
                db=db,
                user_id=current_user.id,
                action_type="chat",
                title=f"Streamed AI Chat ({scope_label})",
                metadata={
                    "conversation_id": conversation.id,
                    "document_id": effective_doc_id,
                    "provider_used": final_event.get("provider"),
                    "model_used": final_event.get("model"),
                    "fallback_used": final_event.get("fallback_used", False),
                },
            )
            db.commit()
            db.refresh(user_msg)
            db.refresh(assistant_msg)
            db.refresh(conversation)

        yield _format_sse(
            "done",
            {
                "conversation_id": conversation.id,
                "conversation_title": conversation.title,
                "document_id": conversation.document_id,
                "user_message": MessageOut.model_validate(user_msg).model_dump(mode="json"),
                "assistant_message": MessageOut.model_validate(assistant_msg).model_dump(mode="json"),
                "provider_used": final_event.get("provider"),
                "fallback_used": final_event.get("fallback_used", False),
                "fallback_reason": final_event.get("fallback_reason"),
                "prompt_used": final_event.get("prompt_used"),
                "context_tokens_estimate": final_event.get("context_tokens_estimate", 0),
                "is_temporary": is_temporary,
            },
        )

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


@router.post(
    "/regenerate",
    response_model=ChatRegenerateResponse,
    summary="Regenerate the latest assistant response in a conversation",
    dependencies=[Depends(chat_rate_limit)],
)
async def regenerate_last_response(
    payload: ChatRegenerateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conversation, messages, last_user_idx, target_user_msg, prior_history = (
        _prepare_regenerate_target(payload.conversation_id, current_user, db)
    )

    try:
        rag_result = await generate_rag_answer_detailed(
            db=db,
            user_id=current_user.id,
            question=target_user_msg.content,
            history_messages=prior_history,
            document_id=conversation.document_id,
            provider=payload.provider,
            model=payload.model,
            prompt_id=payload.prompt_id,
            system_prompt=payload.system_prompt,
            temperature=payload.temperature,
            max_history_messages=payload.max_history_messages,
            use_fallback=payload.use_fallback,
            allow_extractive_fallback=payload.allow_extractive_fallback,
        )
    except InvalidModelSelectionError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except AIProviderNotConfiguredError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    except AIProviderError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(exc),
        ) from exc

    now = datetime.now(timezone.utc)
    trailing_assistant = (
        messages[last_user_idx + 1]
        if last_user_idx + 1 < len(messages)
        and messages[last_user_idx + 1].role == "assistant"
        else None
    )

    if trailing_assistant is not None:
        trailing_assistant.content = rag_result.answer_text
        trailing_assistant.sources = rag_result.sources
        trailing_assistant.model_used = rag_result.model_used
        trailing_assistant.created_at = now
        assistant_msg = trailing_assistant
    else:
        assistant_msg = Message(
            conversation_id=conversation.id,
            role="assistant",
            content=rag_result.answer_text,
            sources=rag_result.sources,
            model_used=rag_result.model_used,
            created_at=now,
        )
        db.add(assistant_msg)

    conversation.updated_at = now
    db.add(conversation)
    record_activity(
        db=db,
        user_id=current_user.id,
        action_type="chat",
        title=f"Regenerated response in {conversation.title}",
        metadata={
            "conversation_id": conversation.id,
            "provider_used": rag_result.provider_used,
            "model_used": rag_result.model_used,
            "fallback_used": rag_result.fallback_used,
        },
    )
    db.commit()
    db.refresh(assistant_msg)
    db.refresh(conversation)

    return ChatRegenerateResponse(
        conversation_id=conversation.id,
        conversation_title=conversation.title,
        document_id=conversation.document_id,
        assistant_message=MessageOut.model_validate(assistant_msg),
        provider_used=rag_result.provider_used,
        fallback_used=rag_result.fallback_used,
        fallback_reason=rag_result.fallback_reason,
        prompt_used=rag_result.prompt_used,
        context_tokens_estimate=rag_result.context_tokens_estimate,
    )


@router.post(
    "/regenerate/stream",
    summary="Stream a regenerated response for the latest user turn over SSE",
    dependencies=[Depends(chat_rate_limit)],
)
async def regenerate_last_response_stream(
    payload: ChatRegenerateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conversation, messages, last_user_idx, target_user_msg, prior_history = (
        _prepare_regenerate_target(payload.conversation_id, current_user, db)
    )

    async def event_generator():
        final_event: Optional[Dict[str, Any]] = None
        try:
            async for event in stream_rag_answer(
                db=db,
                user_id=current_user.id,
                question=target_user_msg.content,
                history_messages=prior_history,
                document_id=conversation.document_id,
                provider=payload.provider,
                model=payload.model,
                prompt_id=payload.prompt_id,
                system_prompt=payload.system_prompt,
                temperature=payload.temperature,
                max_history_messages=payload.max_history_messages,
                use_fallback=payload.use_fallback,
                allow_extractive_fallback=payload.allow_extractive_fallback,
            ):
                if event["type"] == "meta":
                    yield _format_sse(
                        "meta",
                        {
                            "conversation_id": conversation.id,
                            "conversation_title": conversation.title,
                            "document_id": conversation.document_id,
                            "sources": event.get("sources", []),
                            "provider": event.get("provider"),
                            "model": event.get("model"),
                            "prompt_used": event.get("prompt_used"),
                            "context_tokens_estimate": event.get(
                                "context_tokens_estimate", 0
                            ),
                        },
                    )
                elif event["type"] == "delta":
                    yield _format_sse(
                        "delta",
                        {
                            "delta": event["delta"],
                            "provider": event.get("provider"),
                            "model": event.get("model"),
                            "fallback_used": event.get("fallback_used", False),
                        },
                    )
                elif event["type"] == "done":
                    final_event = event
        except (InvalidModelSelectionError, AIProviderNotConfiguredError, AIProviderError) as exc:
            yield _format_sse("error", {"detail": str(exc), "error_code": exc.__class__.__name__})
            return

        if final_event is None:
            yield _format_sse(
                "error",
                {"detail": "AI stream ended without content.", "error_code": "STREAM_EMPTY"},
            )
            return

        now = datetime.now(timezone.utc)
        trailing_assistant = (
            messages[last_user_idx + 1]
            if last_user_idx + 1 < len(messages)
            and messages[last_user_idx + 1].role == "assistant"
            else None
        )
        if trailing_assistant is not None:
            trailing_assistant.content = final_event["content"]
            trailing_assistant.sources = final_event.get("sources", [])
            trailing_assistant.model_used = final_event.get("model")
            trailing_assistant.created_at = now
            assistant_msg = trailing_assistant
        else:
            assistant_msg = Message(
                conversation_id=conversation.id,
                role="assistant",
                content=final_event["content"],
                sources=final_event.get("sources", []),
                model_used=final_event.get("model"),
                created_at=now,
            )
            db.add(assistant_msg)

        conversation.updated_at = now
        db.add(conversation)
        record_activity(
            db=db,
            user_id=current_user.id,
            action_type="chat",
            title=f"Stream-regenerated response in {conversation.title}",
            metadata={
                "conversation_id": conversation.id,
                "provider_used": final_event.get("provider"),
                "model_used": final_event.get("model"),
                "fallback_used": final_event.get("fallback_used", False),
            },
        )
        db.commit()
        db.refresh(assistant_msg)
        db.refresh(conversation)

        yield _format_sse(
            "done",
            {
                "conversation_id": conversation.id,
                "conversation_title": conversation.title,
                "document_id": conversation.document_id,
                "assistant_message": MessageOut.model_validate(assistant_msg).model_dump(mode="json"),
                "provider_used": final_event.get("provider"),
                "fallback_used": final_event.get("fallback_used", False),
                "fallback_reason": final_event.get("fallback_reason"),
                "prompt_used": final_event.get("prompt_used"),
                "context_tokens_estimate": final_event.get("context_tokens_estimate", 0),
            },
        )

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )
