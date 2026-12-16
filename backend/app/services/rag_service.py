import logging
import math
from dataclasses import dataclass
from typing import Any, AsyncIterator, Dict, List, Optional, Tuple

from pgvector.sqlalchemy import Vector
from sqlalchemy import cast
from sqlalchemy.orm import Session

from app.config import settings
from app.models import Document, DocumentChunk, Message
from app.services.ai_provider import (
    AIProviderError,
    AIProviderNotConfiguredError,
    CompletionResult,
    generate_chat_completion,
    generate_chat_completion_with_metadata,
    generate_embeddings,
    stream_chat_completion,
    validate_model_selection,
)
from app.services.context_service import (
    ConversationContextWindow,
    build_contextual_retrieval_query,
    build_conversation_context,
)
from app.services.memory_service import build_personal_memory_prompt
from app.services.prompt_service import resolve_prompt_instructions

logger = logging.getLogger("knowly_ai.rag")

_ORIGINAL_GENERATE_CHAT_COMPLETION = generate_chat_completion


@dataclass
class RetrievedChunk:
    chunk: DocumentChunk
    document: Document
    score: float


@dataclass
class RAGAnswerResult:
    answer_text: str
    sources: List[Dict[str, Any]]
    model_used: Optional[str] = None
    provider_used: Optional[str] = None
    fallback_used: bool = False
    fallback_reason: Optional[str] = None
    prompt_used: Optional[str] = None
    context_tokens_estimate: int = 0


def cosine_similarity(vec_a: List[float], vec_b: List[float]) -> float:
    if not vec_a or not vec_b or len(vec_a) != len(vec_b):
        return 0.0
    dot = sum(a * b for a, b in zip(vec_a, vec_b))
    norm_a = math.sqrt(sum(a * a for a in vec_a))
    norm_b = math.sqrt(sum(b * b for b in vec_b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot / (norm_a * norm_b)


async def retrieve_relevant_chunks(
    db: Session,
    user_id: str,
    query_text: str,
    document_id: Optional[str] = None,
    top_k: int = settings.rag_top_k,
    min_similarity: float = settings.rag_min_similarity,
) -> List[RetrievedChunk]:
    """Retrieve the most relevant user-owned document chunks using pgvector or SQLite cosine fallback."""
    query_vectors = await generate_embeddings([query_text])
    if not query_vectors:
        return []
    query_vec = query_vectors[0]

    dialect_name = db.bind.dialect.name if db.bind is not None else "sqlite"

    if dialect_name == "postgresql":
        distance_expr = cast(
            DocumentChunk.embedding, Vector(settings.embedding_dimensions)
        ).cosine_distance(query_vec)
        stmt = (
            db.query(DocumentChunk, Document, distance_expr.label("distance"))
            .join(Document, DocumentChunk.document_id == Document.id)
            .filter(
                DocumentChunk.user_id == user_id,
                Document.user_id == user_id,
                DocumentChunk.embedding.isnot(None),
            )
        )
        if document_id:
            stmt = stmt.filter(DocumentChunk.document_id == document_id)

        rows = stmt.order_by(distance_expr.asc()).limit(top_k).all()
        results: List[RetrievedChunk] = []
        for chunk, doc, distance in rows:
            score = max(0.0, min(1.0, 1.0 - float(distance)))
            if score >= min_similarity:
                results.append(RetrievedChunk(chunk=chunk, document=doc, score=score))
        return results

    stmt = (
        db.query(DocumentChunk, Document)
        .join(Document, DocumentChunk.document_id == Document.id)
        .filter(
            DocumentChunk.user_id == user_id,
            Document.user_id == user_id,
            DocumentChunk.embedding.isnot(None),
        )
    )
    if document_id:
        stmt = stmt.filter(DocumentChunk.document_id == document_id)

    scored: List[RetrievedChunk] = []
    for chunk, doc in stmt.all():
        if not chunk.embedding:
            continue
        score = cosine_similarity(query_vec, chunk.embedding)
        if score >= min_similarity:
            scored.append(RetrievedChunk(chunk=chunk, document=doc, score=score))

    scored.sort(key=lambda item: item.score, reverse=True)
    return scored[:top_k]


def _retrieve_keyword_chunks(
    db: Session,
    user_id: str,
    query_text: str,
    document_id: Optional[str] = None,
    top_k: int = settings.rag_top_k,
) -> List[RetrievedChunk]:
    """Local keyword overlap retrieval fallback when vector embeddings are unavailable."""
    terms = [t.lower() for t in query_text.split() if len(t.strip()) >= 2]
    stmt = (
        db.query(DocumentChunk, Document)
        .join(Document, DocumentChunk.document_id == Document.id)
        .filter(
            DocumentChunk.user_id == user_id,
            Document.user_id == user_id,
        )
    )
    if document_id:
        stmt = stmt.filter(DocumentChunk.document_id == document_id)

    scored: List[RetrievedChunk] = []
    for chunk, doc in stmt.all():
        hay = chunk.content.lower()
        hits = sum(1 for term in terms if term in hay)
        if hits > 0 or not terms:
            score = min(0.95, 0.35 + (hits / max(1, len(terms))) * 0.6)
            scored.append(RetrievedChunk(chunk=chunk, document=doc, score=score))

    scored.sort(key=lambda item: item.score, reverse=True)
    return scored[:top_k]


def _build_rag_context(retrieved: List[RetrievedChunk]) -> str:
    blocks = []
    for idx, item in enumerate(retrieved, start=1):
        page_label = (
            f"Page {item.chunk.page_number}" if item.chunk.page_number else "Page N/A"
        )
        section_label = (
            f" | Section: {item.chunk.section_title}" if item.chunk.section_title else ""
        )
        blocks.append(
            f"[Source {idx}: {item.document.original_filename} | {page_label}{section_label} | Relevance: {item.score:.2f}]\n"
            f"{item.chunk.content}"
        )
    return "\n\n---\n\n".join(blocks)


def _format_sources(retrieved: List[RetrievedChunk]) -> List[Dict[str, Any]]:
    sources: List[Dict[str, Any]] = []
    for item in retrieved:
        snippet = item.chunk.content.strip()
        if len(snippet) > 240:
            snippet = f"{snippet[:237].rstrip()}..."
        sources.append(
            {
                "document_id": item.document.id,
                "document_name": item.document.original_filename,
                "page_number": item.chunk.page_number,
                "section_title": item.chunk.section_title,
                "chunk_id": item.chunk.id,
                "snippet": snippet,
                "score": round(float(item.score), 4),
            }
        )
    return sources


def _build_extractive_fallback_answer(
    question: str,
    retrieved: List[RetrievedChunk],
) -> str:
    """Grounded extractive answer assembled from top retrieved excerpts when external LLMs fail."""
    if not retrieved:
        return (
            "External AI models are currently unavailable, and no matching excerpts were "
            "found in your uploaded documents for this question."
        )

    lines = [
        "External AI models were unreachable, so here are the most relevant grounded "
        "excerpts from your uploaded documents:\n"
    ]
    for item in retrieved[:3]:
        page_label = (
            f"Page {item.chunk.page_number}" if item.chunk.page_number else "Page N/A"
        )
        excerpt = " ".join(item.chunk.content.strip().split())
        if len(excerpt) > 320:
            excerpt = f"{excerpt[:317].rstrip()}..."
        lines.append(
            f"- **[{item.document.original_filename}, {page_label}]**: {excerpt}"
        )
    return "\n".join(lines)


async def _prepare_rag_prompt(
    db: Session,
    user_id: str,
    question: str,
    history_messages: List[Message],
    document_id: Optional[str] = None,
    prompt_id: Optional[str] = None,
    system_prompt_override: Optional[str] = None,
    temperature: Optional[float] = None,
    max_history_messages: Optional[int] = None,
    allow_keyword_retrieval_fallback: bool = False,
) -> Tuple[
    Optional[str],
    List[Dict[str, str]],
    List[RetrievedChunk],
    float,
    str,
    ConversationContextWindow,
]:
    """Retrieve sources, resolve prompt preset, and build the bounded context window."""
    prompt_base, preset_temp, prompt_label = resolve_prompt_instructions(
        db=db,
        user_id=user_id,
        prompt_id=prompt_id,
        custom_system_prompt=system_prompt_override,
    )
    personal_memory = build_personal_memory_prompt(db=db, user_id=user_id)
    if personal_memory:
        prompt_base = f"{prompt_base}\n\n{personal_memory}"
    effective_temp = temperature if temperature is not None else preset_temp

    chunk_query = db.query(DocumentChunk.id).filter(DocumentChunk.user_id == user_id)
    if document_id:
        chunk_query = chunk_query.filter(DocumentChunk.document_id == document_id)

    has_any_chunks = chunk_query.first() is not None
    empty_ctx = build_conversation_context(
        history_messages, max_messages=max_history_messages
    )

    if not has_any_chunks and not history_messages:
        return (
            "I could not find any processed document content in the selected scope. "
            "Please upload and process a PDF, DOCX, or TXT document first.",
            [],
            [],
            effective_temp,
            prompt_label,
            empty_ctx,
        )

    retrieved: List[RetrievedChunk] = []
    if has_any_chunks:
        try:
            retrieved = await retrieve_relevant_chunks(
                db=db,
                user_id=user_id,
                query_text=question,
                document_id=document_id,
            )
            if not retrieved and history_messages:
                contextual_query = build_contextual_retrieval_query(
                    question, history_messages
                )
                if contextual_query != question:
                    retrieved = await retrieve_relevant_chunks(
                        db=db,
                        user_id=user_id,
                        query_text=contextual_query,
                        document_id=document_id,
                    )
        except AIProviderError:
            if not allow_keyword_retrieval_fallback:
                raise
            retrieved = _retrieve_keyword_chunks(
                db=db,
                user_id=user_id,
                query_text=question,
                document_id=document_id,
            )

    if not retrieved and not history_messages:
        return (
            "The requested information was not found in your uploaded documents. "
            "Try rephrasing your question or uploading additional source files.",
            [],
            [],
            effective_temp,
            prompt_label,
            empty_ctx,
        )

    if not retrieved and history_messages:
        system_prompt = (
            f"{prompt_base}\n\n"
            "No new matching document excerpts were retrieved for this follow-up message. "
            "If the user is asking to clarify, reformat, or build upon the earlier conversation, "
            "answer using ONLY the facts already established in the conversation history. "
            "If the user is asking for new facts not present in the conversation history, "
            "clearly state that the requested information was not found in your uploaded documents. "
            "Never invent facts, document names, or page numbers."
        )
        llm_messages: List[Dict[str, str]] = [
            {"role": "system", "content": system_prompt},
            *empty_ctx.messages,
            {"role": "user", "content": question},
        ]
        return None, llm_messages, [], effective_temp, prompt_label, empty_ctx

    context_text = _build_rag_context(retrieved)
    system_prompt = (
        f"{prompt_base}\n\n"
        "Whenever you state a fact from the excerpts, cite the source document name and page number "
        "(for example: [filename.pdf, Page 2]). "
        "If the provided excerpts do not contain enough information to answer the question, "
        "state clearly that the information is unavailable in the uploaded documents. "
        "Never invent facts, citations, or page numbers."
    )

    llm_messages = [
        {"role": "system", "content": system_prompt},
        *empty_ctx.messages,
        {
            "role": "user",
            "content": (
                f"Document Excerpts:\n{context_text}\n\n"
                f"User Question: {question}"
            ),
        },
    ]
    return None, llm_messages, retrieved, effective_temp, prompt_label, empty_ctx


async def generate_rag_answer_detailed(
    db: Session,
    user_id: str,
    question: str,
    history_messages: List[Message],
    document_id: Optional[str] = None,
    provider: Optional[str] = None,
    model: Optional[str] = None,
    prompt_id: Optional[str] = None,
    system_prompt: Optional[str] = None,
    temperature: Optional[float] = None,
    max_history_messages: Optional[int] = None,
    use_fallback: bool = True,
    allow_extractive_fallback: bool = False,
) -> RAGAnswerResult:
    """Run RAG retrieval, context windowing, prompt application, and LLM generation with fallback."""
    use_extractive = allow_extractive_fallback or settings.ai_local_extractive_fallback
    (
        short_circuit,
        llm_messages,
        retrieved,
        effective_temp,
        prompt_label,
        ctx_window,
    ) = await _prepare_rag_prompt(
        db=db,
        user_id=user_id,
        question=question,
        history_messages=history_messages,
        document_id=document_id,
        prompt_id=prompt_id,
        system_prompt_override=system_prompt,
        temperature=temperature,
        max_history_messages=max_history_messages,
        allow_keyword_retrieval_fallback=use_extractive,
    )

    if short_circuit is not None:
        return RAGAnswerResult(
            answer_text=short_circuit,
            sources=[],
            model_used=None,
            provider_used=None,
            fallback_used=False,
            prompt_used=prompt_label,
            context_tokens_estimate=ctx_window.estimated_tokens,
        )

    sources = _format_sources(retrieved)

    try:
        # Preserve backwards compatibility if generate_chat_completion is monkeypatched in tests
        if (
            provider is None
            and model is None
            and use_fallback
            and generate_chat_completion is not _ORIGINAL_GENERATE_CHAT_COMPLETION
        ):
            answer_text, model_used = await generate_chat_completion(
                messages=llm_messages,
                temperature=effective_temp,
                json_mode=False,
            )
            return RAGAnswerResult(
                answer_text=answer_text,
                sources=sources,
                model_used=model_used,
                provider_used=settings.llm_provider.strip().lower(),
                fallback_used=False,
                prompt_used=prompt_label,
                context_tokens_estimate=ctx_window.estimated_tokens,
            )

        completion: CompletionResult = await generate_chat_completion_with_metadata(
            messages=llm_messages,
            temperature=effective_temp,
            json_mode=False,
            provider=provider,
            model=model,
            fallback=use_fallback,
        )
        return RAGAnswerResult(
            answer_text=completion.content,
            sources=sources,
            model_used=completion.model,
            provider_used=completion.provider,
            fallback_used=completion.fallback_used,
            fallback_reason=completion.fallback_reason,
            prompt_used=prompt_label,
            context_tokens_estimate=ctx_window.estimated_tokens,
        )
    except (AIProviderNotConfiguredError, AIProviderError) as exc:
        if not use_extractive:
            raise
        if not retrieved:
            retrieved = _retrieve_keyword_chunks(
                db=db,
                user_id=user_id,
                query_text=question,
                document_id=document_id,
            )
            sources = _format_sources(retrieved)
        return RAGAnswerResult(
            answer_text=_build_extractive_fallback_answer(question, retrieved),
            sources=sources,
            model_used="extractive-fallback",
            provider_used="local-extractive",
            fallback_used=True,
            fallback_reason=str(exc),
            prompt_used=prompt_label,
            context_tokens_estimate=ctx_window.estimated_tokens,
        )


async def generate_rag_answer(
    db: Session,
    user_id: str,
    question: str,
    history_messages: List[Message],
    document_id: Optional[str] = None,
) -> Tuple[str, List[Dict[str, Any]], Optional[str]]:
    """Backwards-compatible RAG entry point returning (answer_text, sources, model_used)."""
    result = await generate_rag_answer_detailed(
        db=db,
        user_id=user_id,
        question=question,
        history_messages=history_messages,
        document_id=document_id,
    )
    return result.answer_text, result.sources, result.model_used


async def stream_rag_answer(
    db: Session,
    user_id: str,
    question: str,
    history_messages: List[Message],
    document_id: Optional[str] = None,
    provider: Optional[str] = None,
    model: Optional[str] = None,
    prompt_id: Optional[str] = None,
    system_prompt: Optional[str] = None,
    temperature: Optional[float] = None,
    max_history_messages: Optional[int] = None,
    use_fallback: bool = True,
    allow_extractive_fallback: bool = False,
) -> AsyncIterator[Dict[str, Any]]:
    """Stream grounded RAG tokens cleanly after resolving prompt, retrieval, and model selection."""
    chosen_provider, chosen_model = validate_model_selection(provider, model)
    use_extractive = allow_extractive_fallback or settings.ai_local_extractive_fallback

    (
        short_circuit,
        llm_messages,
        retrieved,
        effective_temp,
        prompt_label,
        ctx_window,
    ) = await _prepare_rag_prompt(
        db=db,
        user_id=user_id,
        question=question,
        history_messages=history_messages,
        document_id=document_id,
        prompt_id=prompt_id,
        system_prompt_override=system_prompt,
        temperature=temperature,
        max_history_messages=max_history_messages,
        allow_keyword_retrieval_fallback=use_extractive,
    )

    sources = _format_sources(retrieved)

    if short_circuit is not None:
        yield {
            "type": "meta",
            "sources": [],
            "provider": None,
            "model": None,
            "prompt_used": prompt_label,
            "context_tokens_estimate": ctx_window.estimated_tokens,
        }
        yield {"type": "delta", "delta": short_circuit}
        yield {
            "type": "done",
            "content": short_circuit,
            "sources": [],
            "provider": None,
            "model": None,
            "fallback_used": False,
            "fallback_reason": None,
            "prompt_used": prompt_label,
            "context_tokens_estimate": ctx_window.estimated_tokens,
        }
        return

    yield {
        "type": "meta",
        "sources": sources,
        "provider": chosen_provider,
        "model": chosen_model,
        "prompt_used": prompt_label,
        "context_tokens_estimate": ctx_window.estimated_tokens,
    }

    try:
        async for event in stream_chat_completion(
            messages=llm_messages,
            temperature=effective_temp,
            provider=chosen_provider,
            model=chosen_model,
            fallback=use_fallback,
        ):
            if event["type"] == "delta":
                yield event
            elif event["type"] == "done":
                yield {
                    **event,
                    "sources": sources,
                    "prompt_used": prompt_label,
                    "context_tokens_estimate": ctx_window.estimated_tokens,
                }
    except (AIProviderNotConfiguredError, AIProviderError) as exc:
        if not use_extractive:
            raise
        if not retrieved:
            retrieved = _retrieve_keyword_chunks(
                db=db,
                user_id=user_id,
                query_text=question,
                document_id=document_id,
            )
            sources = _format_sources(retrieved)
        fallback_text = _build_extractive_fallback_answer(question, retrieved)
        yield {"type": "delta", "delta": fallback_text}
        yield {
            "type": "done",
            "content": fallback_text,
            "sources": sources,
            "provider": "local-extractive",
            "model": "extractive-fallback",
            "fallback_used": True,
            "fallback_reason": str(exc),
            "prompt_used": prompt_label,
            "context_tokens_estimate": ctx_window.estimated_tokens,
        }
