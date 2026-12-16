from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models import PromptTemplate


@dataclass(frozen=True)
class BuiltinPromptPreset:
    id: str
    name: str
    description: str
    system_prompt: str
    temperature: float
    is_default: bool = False


BUILTIN_PROMPT_PRESETS: List[BuiltinPromptPreset] = [
    BuiltinPromptPreset(
        id="default_rag",
        name="Grounded Knowledge Assistant",
        description="Strict document-grounded assistant with explicit source and page citations.",
        system_prompt=(
            "You are Knowly AI, a precise personal knowledge assistant. "
            "Answer accurately using ONLY the provided document excerpts and prior grounded conversation history. "
            "Cite source document names and page numbers whenever stating facts."
        ),
        temperature=0.15,
        is_default=True,
    ),
    BuiltinPromptPreset(
        id="concise_executive",
        name="Concise Executive Brief",
        description="Delivers crisp bullet-point takeaways and action-oriented summaries.",
        system_prompt=(
            "You are Knowly AI operating in Concise Executive Brief mode. "
            "Synthesize facts into short scannable bullets with bold headings and key metrics, "
            "grounded strictly in the user's documents with exact page citations."
        ),
        temperature=0.15,
    ),
    BuiltinPromptPreset(
        id="deep_analyst",
        name="Deep Technical Analyst",
        description="Provides thorough, step-by-step analysis and structured comparisons.",
        system_prompt=(
            "You are Knowly AI operating in Deep Technical Analyst mode. "
            "Provide detailed, methodical analysis referencing supporting document evidence, edge cases, "
            "and structured subsections while preserving strict source grounding."
        ),
        temperature=0.20,
    ),
    BuiltinPromptPreset(
        id="study_tutor",
        name="Interactive Study Tutor",
        description="Explains concepts clearly with intuitive examples and quick recap notes.",
        system_prompt=(
            "You are Knowly AI operating as a patient Study Tutor. "
            "Break down complex document concepts clearly step by step using the uploaded sources, "
            "highlighting definitions and key takeaways."
        ),
        temperature=0.25,
    ),
    BuiltinPromptPreset(
        id="code_architect",
        name="Engineering & Code Advisor",
        description="Formats technical architectures, API contracts, and code blocks cleanly.",
        system_prompt=(
            "You are Knowly AI operating as an Engineering & Architecture Advisor. "
            "Present APIs, schemas, and architectural decisions clearly with structured Markdown and code blocks, "
            "citing uploaded technical specs faithfully."
        ),
        temperature=0.15,
    ),
]

PRESET_BY_ID: Dict[str, BuiltinPromptPreset] = {
    preset.id: preset for preset in BUILTIN_PROMPT_PRESETS
}


def list_prompts_for_user(db: Session, user_id: str) -> List[Dict]:
    """Return built-in system presets plus user-created custom prompt templates."""
    items: List[Dict] = [
        {
            "id": preset.id,
            "name": preset.name,
            "description": preset.description,
            "system_prompt": preset.system_prompt,
            "temperature": preset.temperature,
            "is_builtin": True,
            "is_default": preset.is_default,
            "created_at": None,
            "updated_at": None,
        }
        for preset in BUILTIN_PROMPT_PRESETS
    ]

    custom_rows = (
        db.query(PromptTemplate)
        .filter(PromptTemplate.user_id == user_id)
        .order_by(PromptTemplate.updated_at.desc())
        .all()
    )
    for row in custom_rows:
        items.append(
            {
                "id": row.id,
                "name": row.name,
                "description": row.description,
                "system_prompt": row.system_prompt,
                "temperature": row.temperature,
                "is_builtin": False,
                "is_default": row.is_default,
                "created_at": row.created_at,
                "updated_at": row.updated_at,
            }
        )
    return items


def resolve_prompt_instructions(
    db: Session,
    user_id: str,
    prompt_id: Optional[str] = None,
    custom_system_prompt: Optional[str] = None,
) -> Tuple[str, float, str]:
    """Resolve system prompt instructions, temperature, and prompt label."""
    selected_prompt = PRESET_BY_ID["default_rag"].system_prompt
    selected_temp = PRESET_BY_ID["default_rag"].temperature
    selected_label = "default_rag"

    if prompt_id:
        clean_id = prompt_id.strip()
        if clean_id in PRESET_BY_ID:
            preset = PRESET_BY_ID[clean_id]
            selected_prompt = preset.system_prompt
            selected_temp = preset.temperature
            selected_label = preset.id
        else:
            row = db.query(PromptTemplate).filter(PromptTemplate.id == clean_id).first()
            if not row:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Prompt template '{clean_id}' was not found.",
                )
            if row.user_id != user_id:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="You do not have permission to use this prompt template.",
                )
            selected_prompt = row.system_prompt
            selected_temp = row.temperature
            selected_label = row.name

    if custom_system_prompt and custom_system_prompt.strip():
        selected_prompt = f"{selected_prompt}\n\nAdditional user instructions:\n{custom_system_prompt.strip()}"
        selected_label = f"{selected_label}+custom"

    return selected_prompt, selected_temp, selected_label
