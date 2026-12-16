from typing import Any, Dict, Optional

from sqlalchemy.orm import Session

from app.models import Document, DocumentChunk
from app.services.ai_provider import (
    AIProviderError,
    AIProviderNotConfiguredError,
    generate_chat_completion_with_metadata,
)

TOOL_PROMPTS: Dict[str, str] = {
    "coding": (
        "You are Knowly AI Coding Assistant. Write clean, well-structured, production-ready code, "
        "explain key design choices concisely, and highlight edge cases or tests."
    ),
    "writing": (
        "You are Knowly AI Writing Assistant. Craft clear, engaging, well-structured prose tailored to the requested tone."
    ),
    "email": (
        "You are Knowly AI Email Generator. Output a clear Subject line followed by a concise, well-formatted professional email."
    ),
    "presentation": (
        "You are Knowly AI Presentation Generator. Create a slide-by-slide Markdown outline (Slide 1, Slide 2, ...) "
        "with crisp bullet points and brief Speaker Notes for every slide."
    ),
    "notes": (
        "You are Knowly AI Notes Generator. Convert input or document context into structured study/meeting notes with Key Concepts, Action Items, and Summary."
    ),
    "translator": (
        "You are Knowly AI Translator. Translate accurately into the requested target language while preserving tone, formatting, and technical terms."
    ),
    "grammar": (
        "You are Knowly AI Grammar & Style Checker. Provide the Corrected Text first, followed by a bullet list of grammar, clarity, and punctuation improvements."
    ),
    "study": (
        "You are Knowly AI Study Assistant. Generate clear concept explanations, 3–5 practice quiz questions with an Answer Key, and key flashcards."
    ),
}


def _build_local_tool_fallback(
    tool: str,
    prompt: str,
    target_language: Optional[str],
    tone: Optional[str],
    prog_lang: Optional[str],
    doc_name: Optional[str],
    doc_excerpt: str,
) -> str:
    ctx_note = f"\n\n**Document Grounding ({doc_name}):**\n{doc_excerpt[:400]}" if doc_excerpt else ""
    if tool == "coding":
        lang = prog_lang or "python"
        return (
            f"### {lang.title()} Solution Outline\n\n"
            f"```{lang.lower()}\n# Task: {prompt[:120]}\ndef solve(data):\n    return data\n```\n"
            f"- Structure kept modular for testability.{ctx_note}"
        )
    if tool == "email":
        return (
            f"**Subject:** Regarding: {prompt[:70]}\n\n"
            f"Hi Team,\n\nI am writing with a {tone or 'professional'} update regarding {prompt}.\n\n"
            f"Best regards,\nKnowly AI User{ctx_note}"
        )
    if tool == "presentation":
        return (
            f"### Slide 1: Overview — {prompt[:60]}\n- Core objective and scope\n- Speaker Notes: Introduce the central theme.\n\n"
            f"### Slide 2: Key Insights\n- Highlighted findings and execution milestones\n- Speaker Notes: Walk through supporting evidence.{ctx_note}"
        )
    if tool == "grammar":
        cleaned = " ".join(prompt.strip().split())
        if cleaned and cleaned[-1] not in ".!?":
            cleaned += "."
        return f"**Corrected Text:**\n{cleaned}\n\n**Notes:**\n- Normalized spacing and terminal punctuation."
    if tool == "translator":
        return (
            f"**Target Language:** {target_language or 'Spanish'}\n\n"
            f"Source text queued for neural translation (configure LLM_API_KEY for full neural translation):\n> {prompt}{ctx_note}"
        )
    if tool == "study":
        return (
            f"### Study Guide: {prompt[:80]}\n"
            f"- **Core Concept:** Review foundational principles from your notes.\n"
            f"- **Practice Question 1:** What is the primary takeaway of {prompt[:60]}?\n"
            f"- **Flashcard:** Key term summary.{ctx_note}"
        )
    return f"### {tool.title()} Output\n\nStructured draft generated for: **{prompt[:120]}**{ctx_note}"


async def run_productivity_tool(
    db: Session,
    user_id: str,
    tool: str,
    prompt: str,
    target_language: Optional[str] = None,
    tone: Optional[str] = None,
    programming_language: Optional[str] = None,
    document_id: Optional[str] = None,
    allow_extractive_fallback: bool = True,
) -> Dict[str, Any]:
    doc_name: Optional[str] = None
    doc_excerpt = ""
    if document_id:
        doc = db.query(Document).filter(Document.id == document_id, Document.user_id == user_id).first()
        if doc:
            doc_name = doc.original_filename
            chunks = (
                db.query(DocumentChunk)
                .filter(DocumentChunk.document_id == doc.id, DocumentChunk.user_id == user_id)
                .order_by(DocumentChunk.chunk_index.asc())
                .limit(3)
                .all()
            )
            doc_excerpt = "\n\n".join(c.content[:500] for c in chunks)

    system_msg = TOOL_PROMPTS[tool]
    details = []
    if tone:
        details.append(f"Tone: {tone}")
    if target_language:
        details.append(f"Target Language: {target_language}")
    if programming_language:
        details.append(f"Programming Language: {programming_language}")
    if doc_excerpt:
        details.append(f"Document Reference ({doc_name}):\n{doc_excerpt}")

    user_content = "\n".join(details) + ("\n\n" if details else "") + f"Request:\n{prompt}"

    try:
        res = await generate_chat_completion_with_metadata(
            messages=[
                {"role": "system", "content": system_msg},
                {"role": "user", "content": user_content},
            ],
            temperature=0.25,
            fallback=True,
        )
        return {
            "tool": tool,
            "output": res.content,
            "metadata": {
                "tone": tone,
                "target_language": target_language,
                "programming_language": programming_language,
                "document_name": doc_name,
            },
            "model_used": res.model,
            "fallback_used": res.fallback_used,
        }
    except (AIProviderNotConfiguredError, AIProviderError):
        if not allow_extractive_fallback:
            raise
        return {
            "tool": tool,
            "output": _build_local_tool_fallback(
                tool, prompt, target_language, tone, programming_language, doc_name, doc_excerpt
            ),
            "metadata": {
                "tone": tone,
                "target_language": target_language,
                "programming_language": programming_language,
                "document_name": doc_name,
            },
            "model_used": f"local-{tool}-fallback",
            "fallback_used": True,
        }
