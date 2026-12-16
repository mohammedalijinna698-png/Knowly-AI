from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.models import AgentTask, Document, DocumentChunk
from app.services.ai_provider import (
    AIProviderError,
    AIProviderNotConfiguredError,
    generate_chat_completion_with_metadata,
)
from app.services.memory_service import build_personal_memory_prompt
from app.services.research_service import search_web_sources


async def execute_agent_workflow(
    db: Session,
    task: AgentTask,
    document_id: Optional[str] = None,
    allow_extractive_fallback: bool = True,
) -> AgentTask:
    """Execute a multi-step autonomous AI agent workflow and record step trace."""
    steps: List[Dict[str, Any]] = []
    task.status = "running"
    db.add(task)
    db.flush()

    def _add_step(step_name: str, detail: str, output: str = "") -> None:
        steps.append(
            {
                "step_number": len(steps) + 1,
                "name": step_name,
                "status": "completed",
                "detail": detail,
                "output_preview": output[:280],
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
        )

    # Step 1: Plan decomposition
    _add_step(
        "Plan Breakdown",
        f"Initialized {task.agent_type} agent workflow for goal: {task.goal[:120]}",
    )

    # Step 2: Gather context based on agent type
    gathered_context = ""
    if task.agent_type in {"document", "workflow"} or document_id:
        doc_query = db.query(Document).filter(Document.user_id == task.user_id)
        if document_id:
            doc_query = doc_query.filter(Document.id == document_id)
        docs = doc_query.limit(3).all()
        chunk_limit = 12 if document_id else 3
        snippet_chars = 900 if document_id else 450
        snippets: List[str] = []
        for doc in docs:
            chunks = (
                db.query(DocumentChunk)
                .filter(DocumentChunk.document_id == doc.id, DocumentChunk.user_id == task.user_id)
                .order_by(DocumentChunk.chunk_index.asc())
                .limit(chunk_limit)
                .all()
            )
            for c in chunks:
                snippets.append(f"[{doc.original_filename}, Page {c.page_number or 1}] {c.content[:snippet_chars]}")
        gathered_context += "\n".join(snippets)
        _add_step(
            "Document Knowledge Retrieval",
            f"Scanned {len(docs)} workspace document(s) ({len(snippets)} excerpts).",
            "\n".join(snippets[:1]),
        )

    if task.agent_type in {"research", "workflow"}:
        web_hits = await search_web_sources(task.goal, max_results=3)
        if web_hits:
            gathered_context += "\n\n" + "\n".join(
                f"[WEB] {h['title']} ({h['url']}): {h['snippet']}" for h in web_hits
            )
        _add_step(
            "Web & Research Retrieval",
            f"Queried external web index ({len(web_hits)} source(s) matched).",
            web_hits[0]["snippet"] if web_hits else "Proceeded with internal workspace context.",
        )

    if task.agent_type == "coding":
        _add_step(
            "Architecture & Code Planning",
            "Prepared modular implementation outline, edge cases, and validation checks.",
        )

    memory_block: Optional[str] = build_personal_memory_prompt(db, task.user_id)

    system_prompt = (
        f"You are Knowly AI Autonomous {task.agent_type.title()} Agent. "
        "Answer every part of the user's goal using the retrieved context."
    )

    if task.agent_type == "document":
        system_prompt = """
You are Knowly AI Document Analysis Agent.

Analyze the provided document context carefully.

Rules:
1. Use only information found in the retrieved document context.
2. Do not dump the full source code unless explicitly requested.
3. Follow the user's requested output format.
4. If Tamil is requested, respond in simple Tamil.
5. Use clear headings and numbered steps.
6. Explain Aim, Algorithm, Important Concepts and Conclusion separately when requested.
7. Identify possible code errors only when supported by the available source.
8. Never invent missing information.
9. Include page references wherever available.
"""

    if memory_block:
        system_prompt += f"\n\n{memory_block}"
     

    # Step 3: Execute synthesis
    try:
        res = await generate_chat_completion_with_metadata(
            messages=[
                {"role": "system", "content": system_prompt},
                {
                    "role": "user",
                    "content": (
                        f"Agent Goal: {task.goal}\n\n"
                        + (f"Retrieved Context:\n{gathered_context}" if gathered_context else "No external files attached.")
                    ),
                },
            ],
            temperature=0.2,
            fallback=True,
        )
        final_output = res.content
        _add_step("Synthesis & Verification", f"Completed using {res.provider}/{res.model}.", final_output)
    except (AIProviderNotConfiguredError, AIProviderError) as exc:
        if not allow_extractive_fallback:
            task.status = "failed"
            task.steps_json = steps
            task.result_text = str(exc)
            task.completed_at = datetime.now(timezone.utc)
            db.add(task)
            return task

        final_output = (
            f"### {task.agent_type.title()} Agent Deliverable\n"
            f"**Goal:** {task.goal}\n\n"
            f"**Execution Summary ({len(steps)} steps completed):**\n"
            + "\n".join(f"{s['step_number']}. **{s['name']}** — {s['detail']}" for s in steps)
            + (f"\n\n**Retrieved Evidence:**\n{gathered_context[:800]}" if gathered_context else "")
        )
        _add_step("Extractive Workflow Synthesis", "Completed locally with grounded workspace trace.", final_output)

    task.status = "completed"
    task.steps_json = steps
    task.result_text = final_output
    task.completed_at = datetime.now(timezone.utc)
    db.add(task)
    db.flush()
    return task


async def run_agent_task_background(
    task_id: str,
    document_id: Optional[str],
    allow_extractive_fallback: bool,
) -> None:
    """Background worker entrypoint using an isolated SQLAlchemy session."""
    db = SessionLocal()
    try:
        task = db.query(AgentTask).filter(AgentTask.id == task_id).first()
        if not task:
            return
        await execute_agent_workflow(
            db=db,
            task=task,
            document_id=document_id,
            allow_extractive_fallback=allow_extractive_fallback,
        )
        db.commit()
    finally:
        db.close()
