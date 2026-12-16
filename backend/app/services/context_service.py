from dataclasses import dataclass
from typing import Dict, List, Optional

from app.config import settings
from app.models import Message


@dataclass
class ConversationContextWindow:
    messages: List[Dict[str, str]]
    total_messages: int
    included_messages: int
    dropped_messages: int
    estimated_tokens: int
    has_summary_prefix: bool = False


def estimate_tokens(text: str) -> int:
    """Fast heuristic token estimator (~4 chars per token)."""
    if not text:
        return 0
    return max(1, (len(text) + 3) // 4)


def build_contextual_retrieval_query(
    question: str,
    history_messages: List[Message],
) -> str:
    """Enrich short follow-up questions with recent user turns so retrieval stays on-topic."""
    recent_user_turns = [
        m.content.strip()
        for m in history_messages
        if m.role == "user" and m.content.strip()
    ][-2:]
    if not recent_user_turns:
        return question
    combined = " ".join([*recent_user_turns, question.strip()])
    return combined[:1500]


def _summarize_dropped_history(dropped: List[Message]) -> str:
    highlights: List[str] = []
    for msg in dropped:
        if msg.role != "user":
            continue
        cleaned = " ".join(msg.content.strip().split())
        if not cleaned:
            continue
        snippet = f"{cleaned[:110]}..." if len(cleaned) > 110 else cleaned
        highlights.append(f"- {snippet}")
    if not highlights:
        return ""
    capped = highlights[-5:]
    return (
        "Earlier topics discussed in this conversation:\n"
        + "\n".join(capped)
    )


def build_conversation_context(
    history_messages: List[Message],
    max_messages: Optional[int] = None,
    max_chars: Optional[int] = None,
) -> ConversationContextWindow:
    """Select the newest conversation turns within message and character budgets."""
    turn_limit = (
        max_messages if max_messages is not None else settings.rag_history_messages
    )
    char_budget = max_chars if max_chars is not None else settings.rag_context_max_chars

    valid_turns = [
        m for m in history_messages if m.role in {"user", "assistant"} and m.content.strip()
    ]
    total_messages = len(valid_turns)

    if turn_limit <= 0 or char_budget <= 0 or total_messages == 0:
        return ConversationContextWindow(
            messages=[],
            total_messages=total_messages,
            included_messages=0,
            dropped_messages=total_messages,
            estimated_tokens=0,
            has_summary_prefix=False,
        )

    candidate_slice = valid_turns[-turn_limit:]
    selected_reversed: List[Dict[str, str]] = []
    used_chars = 0
    selected_count = 0

    for msg in reversed(candidate_slice):
        text = msg.content.strip()
        msg_len = len(text)
        if selected_reversed and used_chars + msg_len > char_budget:
            break
        if msg_len > char_budget and not selected_reversed:
            text = f"{text[: char_budget - 3].rstrip()}..."
            msg_len = len(text)
        selected_reversed.append({"role": msg.role, "content": text})
        used_chars += msg_len
        selected_count += 1

    selected = list(reversed(selected_reversed))
    dropped_count = max(0, total_messages - selected_count)
    dropped_slice = valid_turns[:dropped_count] if dropped_count > 0 else []
    summary_note = _summarize_dropped_history(dropped_slice)

    has_summary_prefix = False
    if summary_note:
        selected.insert(0, {"role": "system", "content": summary_note})
        used_chars += len(summary_note)
        has_summary_prefix = True

    return ConversationContextWindow(
        messages=selected,
        total_messages=total_messages,
        included_messages=selected_count,
        dropped_messages=dropped_count,
        estimated_tokens=estimate_tokens(" ".join(item["content"] for item in selected)),
        has_summary_prefix=has_summary_prefix,
    )
