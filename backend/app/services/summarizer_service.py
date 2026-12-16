import json
import logging
import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Tuple

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models import Document, DocumentChunk, Summary
from app.services.ai_provider import generate_chat_completion

logger = logging.getLogger("knowly_ai.summarizer")

MAX_SUMMARY_INPUT_CHARS = 32000

SUMMARY_LENGTH_GUIDANCE = {
    "short": "Provide a concise 2-4 sentence executive summary.",
    "medium": "Provide a clear 2-3 paragraph summary highlighting core themes, outcomes, and findings.",
    "detailed": "Provide an in-depth, well-structured multi-section summary covering major topics, evidence, and conclusions.",
}


def _parse_json_payload(raw_text: str) -> Dict[str, Any]:
    cleaned = raw_text.strip()
    fence_match = re.search(r"```(?:json)?\s*(.*?)\s*```", cleaned, re.DOTALL)
    if fence_match:
        cleaned = fence_match.group(1).strip()

    try:
        parsed = json.loads(cleaned)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        pass

    return {
        "summary_text": raw_text.strip(),
        "key_points": [],
        "important_definitions": [],
        "chapter_summaries": [],
    }


def _normalize_key_points(raw: Any) -> List[str]:
    if not isinstance(raw, list):
        return []
    return [str(item).strip() for item in raw if str(item).strip()]


def _normalize_definitions(raw: Any) -> List[Dict[str, str]]:
    if not isinstance(raw, list):
        return []
    results: List[Dict[str, str]] = []
    for item in raw:
        if isinstance(item, dict):
            term = str(item.get("term", "")).strip()
            definition = str(item.get("definition", "")).strip()
            if term and definition:
                results.append({"term": term, "definition": definition})
    return results


def _normalize_chapters(raw: Any) -> List[Dict[str, str]]:
    if not isinstance(raw, list):
        return []
    results: List[Dict[str, str]] = []
    for item in raw:
        if isinstance(item, dict):
            chapter = str(item.get("chapter", "")).strip()
            summary = str(item.get("summary", "")).strip()
            if chapter and summary:
                results.append({"chapter": chapter, "summary": summary})
    return results


async def generate_or_get_summary(
    db: Session,
    user_id: str,
    document: Document,
    summary_type: str,
    regenerate: bool = False,
) -> Tuple[Summary, bool]:
    """Generate (or retrieve saved) structured summary for a user-owned document."""
    normalized_type = summary_type.strip().lower()
    if normalized_type not in SUMMARY_LENGTH_GUIDANCE:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="summary_type must be one of: short, medium, detailed.",
        )

    existing = (
        db.query(Summary)
        .filter(
            Summary.user_id == user_id,
            Summary.document_id == document.id,
            Summary.summary_type == normalized_type,
        )
        .first()
    )
    if existing and not regenerate:
        return existing, True

    chunks = (
        db.query(DocumentChunk)
        .filter(
            DocumentChunk.document_id == document.id,
            DocumentChunk.user_id == user_id,
        )
        .order_by(DocumentChunk.chunk_index.asc())
        .all()
    )
    if not chunks:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Document has no extracted text chunks available to summarize.",
        )

    assembled_parts: List[str] = []
    char_total = 0
    for ch in chunks:
        header = []
        if ch.page_number:
            header.append(f"Page {ch.page_number}")
        if ch.section_title:
            header.append(ch.section_title)
        prefix = f"[{' | '.join(header)}]\n" if header else ""
        block = f"{prefix}{ch.content}"
        if char_total + len(block) > MAX_SUMMARY_INPUT_CHARS:
            remaining = MAX_SUMMARY_INPUT_CHARS - char_total
            if remaining > 200:
                assembled_parts.append(block[:remaining])
            break
        assembled_parts.append(block)
        char_total += len(block) + 2

    doc_content = "\n\n".join(assembled_parts)
    guidance = SUMMARY_LENGTH_GUIDANCE[normalized_type]

    system_prompt = (
        "You are Knowly AI, an expert document summarization assistant. "
        "Analyze ONLY the provided document text and return a valid JSON object with these exact keys:\n"
        '- "summary_text": string\n'
        '- "key_points": array of concise takeaway strings\n'
        '- "important_definitions": array of {"term": string, "definition": string} objects for key terms defined or explained in the text (empty array if none)\n'
        '- "chapter_summaries": array of {"chapter": string, "summary": string} objects when distinct sections, chapters, or pages exist (empty array if not applicable)\n'
        "Do not invent facts not present in the source text."
    )
    user_prompt = (
        f"Document: {document.original_filename} ({document.file_type})\n"
        f"Requested Depth: {normalized_type.upper()} — {guidance}\n\n"
        f"Source Content:\n{doc_content}"
    )

    raw_response, model_used = await generate_chat_completion(
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        temperature=0.2,
        json_mode=True,
    )

    parsed = _parse_json_payload(raw_response)
    summary_text = str(parsed.get("summary_text", "")).strip() or raw_response.strip()
    key_points = _normalize_key_points(parsed.get("key_points"))
    important_definitions = _normalize_definitions(parsed.get("important_definitions"))
    chapter_summaries = _normalize_chapters(parsed.get("chapter_summaries"))
    now = datetime.now(timezone.utc)

    if existing:
        existing.summary_text = summary_text
        existing.key_points = key_points
        existing.important_definitions = important_definitions
        existing.chapter_summaries = chapter_summaries
        existing.model_used = model_used
        existing.updated_at = now
        db.add(existing)
        db.flush()
        return existing, False

    created = Summary(
        user_id=user_id,
        document_id=document.id,
        summary_type=normalized_type,
        summary_text=summary_text,
        key_points=key_points,
        important_definitions=important_definitions,
        chapter_summaries=chapter_summaries,
        model_used=model_used,
        created_at=now,
        updated_at=now,
    )
    db.add(created)
    db.flush()
    return created, False
