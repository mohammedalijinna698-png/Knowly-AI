from typing import List, Optional

from sqlalchemy.orm import Session

from app.models import User, UserMemory


def build_personal_memory_prompt(db: Session, user_id: str) -> str:
    """Assemble active custom instructions, user preferences, and enabled personal knowledge memories."""
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        return ""

    sections: List[str] = []
    if user.custom_instructions and user.custom_instructions.strip():
        sections.append(f"User Custom Instructions:\n{user.custom_instructions.strip()}")

    prefs = user.preferences_json or {}
    if isinstance(prefs, dict) and prefs:
        pref_lines = [f"- {k}: {v}" for k, v in prefs.items() if v not in (None, "")]
        if pref_lines:
            sections.append("User Preferences:\n" + "\n".join(pref_lines[:8]))

    memories = (
        db.query(UserMemory)
        .filter(UserMemory.user_id == user_id, UserMemory.enabled.is_(True))
        .order_by(UserMemory.updated_at.desc())
        .limit(15)
        .all()
    )
    if memories:
        mem_lines = [f"- [{m.category}] {m.key}: {m.content}" for m in memories]
        sections.append("Personal AI Memory:\n" + "\n".join(mem_lines))

    return "\n\n".join(sections)
