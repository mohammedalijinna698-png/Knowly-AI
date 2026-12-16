import json
import re
from collections import Counter
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

from app.models import Document, DocumentChunk
from app.services.ai_provider import (
    AIProviderError,
    AIProviderNotConfiguredError,
    generate_chat_completion_with_metadata,
)

_STOPWORDS = {
    "about",
    "above",
    "after",
    "again",
    "against",
    "between",
    "could",
    "every",
    "first",
    "from",
    "have",
    "into",
    "more",
    "most",
    "other",
    "should",
    "since",
    "some",
    "such",
    "than",
    "that",
    "their",
    "there",
    "these",
    "they",
    "this",
    "those",
    "through",
    "under",
    "using",
    "very",
    "what",
    "when",
    "where",
    "which",
    "while",
    "with",
    "would",
    "your",
}


def extract_top_keywords(texts: List[str], limit: int = 12) -> List[str]:
    counts: Counter[str] = Counter()
    for block in texts:
        for word in re.findall(r"[A-Za-z][A-Za-z0-9_-]{3,}", block.lower()):
            if word not in _STOPWORDS:
                counts[word] += 1
    return [word for word, _ in counts.most_common(limit)]


def analyze_document_record(
    db: Session, document: Document, user_id: str
) -> Dict[str, Any]:
    chunks = (
        db.query(DocumentChunk)
        .filter(
            DocumentChunk.document_id == document.id,
            DocumentChunk.user_id == user_id,
        )
        .order_by(DocumentChunk.chunk_index.asc())
        .all()
    )
    sections: List[str] = []
    seen_sections = set()
    total_tokens = 0
    for c in chunks:
        total_tokens += c.token_estimate or 0
        if c.section_title and c.section_title not in seen_sections:
            seen_sections.add(c.section_title)
            sections.append(c.section_title)

    keywords = extract_top_keywords([c.content for c in chunks], limit=12)
    return {
        "document_id": document.id,
        "filename": document.original_filename,
        "file_type": document.file_type,
        "category": document.category,
        "size_bytes": document.size_bytes,
        "page_count": document.page_count,
        "word_count": document.word_count,
        "chunk_count": document.chunk_count,
        "estimated_tokens": total_tokens,
        "sections": sections[:25],
        "top_keywords": keywords,
        "preview_snippets": chunks[:5],
    }


def _build_extractive_comparison(
    docs: List[Document],
    doc_chunks_map: Dict[str, List[DocumentChunk]],
    focus: Optional[str],
) -> Tuple[str, List[str], List[str], List[str]]:
    doc_keywords = {
        doc.id: set(
            extract_top_keywords(
                [c.content for c in doc_chunks_map.get(doc.id, [])], limit=15
            )
        )
        for doc in docs
    }
    shared_terms = (
        set.intersection(*doc_keywords.values()) if doc_keywords else set()
    )
    similarities = []
    if shared_terms:
        similarities.append(
            "Shared core concepts across all compared documents: "
            + ", ".join(sorted(shared_terms)[:8])
        )
    types_str = ", ".join(sorted({d.file_type for d in docs}))
    similarities.append(
        f"Compared {len(docs)} documents ({types_str}) totaling "
        f"{sum(d.word_count for d in docs)} words across "
        f"{sum(d.chunk_count for d in docs)} indexed sections."
    )

    differences = []
    for doc in docs:
        others = set().union(
            *(kw for did, kw in doc_keywords.items() if did != doc.id)
        )
        unique_terms = sorted(doc_keywords[doc.id] - others)[:6]
        page_label = f"{doc.page_count} page(s)/sheet(s)" if doc.page_count else "N/A"
        differences.append(
            f"{doc.original_filename} ({doc.file_type}, {doc.word_count} words, {page_label}): "
            + (
                f"Distinct topics include {', '.join(unique_terms)}."
                if unique_terms
                else "No distinct high-frequency terms beyond shared themes."
            )
        )

    insights = [
        f"{doc.original_filename}: "
        + (
            " ".join(doc_chunks_map[doc.id][0].content.strip().split())[:180]
            if doc_chunks_map.get(doc.id)
            else "No extracted chunks available."
        )
        for doc in docs
    ]
    focus_note = f" (Focus: {focus.strip()})" if focus and focus.strip() else ""
    summary = (
        f"Extractive comparison across {', '.join(d.original_filename for d in docs)}"
        f"{focus_note}. Highlighted {len(similarities)} shared themes and "
        f"{len(differences)} document-specific profiles."
    )
    return summary, similarities, differences, insights


async def compare_documents_service(
    db: Session,
    docs: List[Document],
    user_id: str,
    focus: Optional[str] = None,
    allow_extractive_fallback: bool = True,
) -> Dict[str, Any]:
    doc_chunks_map: Dict[str, List[DocumentChunk]] = {}
    citations: List[Dict[str, Any]] = []
    prompt_blocks: List[str] = []

    for doc in docs:
        chunks = (
            db.query(DocumentChunk)
            .filter(
                DocumentChunk.document_id == doc.id,
                DocumentChunk.user_id == user_id,
            )
            .order_by(DocumentChunk.chunk_index.asc())
            .limit(4)
            .all()
        )
        doc_chunks_map[doc.id] = chunks
        snippet_texts = []
        for idx, ch in enumerate(chunks):
            page_lbl = f"Page/Sheet {ch.page_number}" if ch.page_number else "Section"
            snippet_texts.append(f"[{page_lbl}] {ch.content[:550]}")
            if idx < 2:
                snippet = ch.content.strip()
                if len(snippet) > 220:
                    snippet = f"{snippet[:217].rstrip()}..."
                citations.append(
                    {
                        "document_id": doc.id,
                        "document_name": doc.original_filename,
                        "page_number": ch.page_number,
                        "section_title": ch.section_title,
                        "chunk_id": ch.id,
                        "snippet": snippet,
                        "score": 1.0,
                    }
                )
        prompt_blocks.append(
            f"=== DOCUMENT: {doc.original_filename} ({doc.file_type}, {doc.word_count} words) ===\n"
            + ("\n\n".join(snippet_texts) if snippet_texts else "(No extracted text)")
        )

    focus_instruction = (
        f"\nComparison Focus Requested by User: {focus.strip()}\n"
        if focus and focus.strip()
        else ""
    )

    messages = [
        {
            "role": "system",
            "content": (
                "You are Knowly AI Document Intelligence. Compare the uploaded documents accurately "
                "using ONLY the provided excerpts. Return valid JSON with keys: "
                '"comparison_summary" (string), "similarities" (list of strings), '
                '"differences" (list of strings), and "key_insights" (list of strings). '
                "Cite document names and page/sheet numbers in your points."
            ),
        },
        {
            "role": "user",
            "content": f"{focus_instruction}\n" + "\n\n".join(prompt_blocks),
        },
    ]

    try:
        result = await generate_chat_completion_with_metadata(
            messages=messages,
            temperature=0.15,
            json_mode=True,
            fallback=True,
        )
        parsed = json.loads(result.content)
        return {
            "documents": docs,
            "comparison_summary": str(parsed.get("comparison_summary") or "").strip()
            or "Comparison completed.",
            "similarities": [str(x) for x in parsed.get("similarities", [])][:8],
            "differences": [str(x) for x in parsed.get("differences", [])][:8],
            "key_insights": [str(x) for x in parsed.get("key_insights", [])][:8],
            "citations": citations,
            "model_used": result.model,
            "fallback_used": result.fallback_used,
        }
    except (AIProviderNotConfiguredError, AIProviderError, json.JSONDecodeError, ValueError):
        if not allow_extractive_fallback:
            raise
        summary, sims, diffs, insights = _build_extractive_comparison(
            docs, doc_chunks_map, focus
        )
        return {
            "documents": docs,
            "comparison_summary": summary,
            "similarities": sims,
            "differences": diffs,
            "key_insights": insights,
            "citations": citations,
            "model_used": "extractive-compare",
            "fallback_used": True,
        }
