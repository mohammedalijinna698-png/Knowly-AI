import re
import textwrap
from typing import List

from app.models import Conversation, Message


def sanitize_export_filename(title: str, extension: str) -> str:
    slug = re.sub(r"[^A-Za-z0-9._-]+", "_", (title or "conversation").strip())
    slug = slug.strip("_")[:64] or "conversation"
    return f"knowly_{slug}.{extension}"


def format_conversation_as_txt(
    conversation: Conversation,
    messages: List[Message],
    document_name: str,
) -> str:
    lines = [
        f"Knowly AI — Conversation Export",
        f"Title: {conversation.title}",
        f"Scope: {document_name}",
        f"Category: {conversation.category}",
        f"Folder: {conversation.folder or 'Unfiled'}",
        f"Pinned: {'Yes' if conversation.pinned else 'No'} | Starred: {'Yes' if conversation.starred else 'No'}",
        f"Exported: {conversation.updated_at.isoformat() if conversation.updated_at else ''}",
        "=" * 72,
        "",
    ]

    if not messages:
        lines.append("(No messages in this conversation.)")
    else:
        for msg in messages:
            role_label = "You" if msg.role == "user" else "Knowly AI"
            ts = msg.created_at.strftime("%Y-%m-%d %H:%M UTC") if msg.created_at else ""
            edited_suffix = " [Edited]" if getattr(msg, "edited_at", None) else ""
            model_suffix = f" ({msg.model_used})" if msg.model_used else ""
            lines.append(f"[{role_label}{model_suffix} • {ts}{edited_suffix}]")
            lines.append(msg.content.strip())
            if msg.sources:
                src_labels = [
                    f"{s.get('document_name', 'Source')}"
                    + (f" p.{s.get('page_number')}" if s.get("page_number") else "")
                    for s in msg.sources
                ]
                lines.append("Sources: " + "; ".join(src_labels))
            lines.append("-" * 48)
            lines.append("")

    return "\n".join(lines)


def _escape_pdf_text(text: str) -> str:
    ascii_safe = text.encode("latin-1", errors="replace").decode("latin-1")
    return (
        ascii_safe.replace("\\", "\\\\")
        .replace("(", "\\(")
        .replace(")", "\\)")
    )


def format_conversation_as_pdf(
    conversation: Conversation,
    messages: List[Message],
    document_name: str,
) -> bytes:
    """Render a clean multi-page PDF transcript without external PDF generation binaries."""
    txt = format_conversation_as_txt(conversation, messages, document_name)
    wrapped_lines: List[str] = []
    for raw_line in txt.splitlines():
        if not raw_line.strip():
            wrapped_lines.append("")
            continue
        wrapped_lines.extend(textwrap.wrap(raw_line, width=88) or [""])

    lines_per_page = 46
    pages = [
        wrapped_lines[i : i + lines_per_page]
        for i in range(0, max(1, len(wrapped_lines)), lines_per_page)
    ]

    # Object layout: 1=Catalog, 2=Pages, 3=Helvetica Font, then pairs (Page, ContentStream)
    objects: List[bytes] = []
    page_ids: List[int] = []
    next_id = 4
    for _ in pages:
        page_ids.append(next_id)
        next_id += 2

    kids_ref = " ".join(f"{pid} 0 R" for pid in page_ids)
    objects.append(b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n")
    objects.append(
        f"2 0 obj\n<< /Type /Pages /Kids [{kids_ref}] /Count {len(pages)} >>\nendobj\n".encode(
            "ascii"
        )
    )
    objects.append(
        b"3 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n"
    )

    for idx, page_lines in enumerate(pages):
        page_id = page_ids[idx]
        stream_id = page_id + 1

        stream_cmds = ["BT", "/F1 10 Tf", "14 TL", "48 752 Td"]
        for line_idx, line in enumerate(page_lines):
            escaped = _escape_pdf_text(line)
            if line_idx == 0:
                stream_cmds.append(f"({escaped}) Tj")
            else:
                stream_cmds.append(f"T* ({escaped}) Tj")
        stream_cmds.append("ET")
        stream_data = "\n".join(stream_cmds).encode("latin-1", errors="replace")

        objects.append(
            (
                f"{page_id} 0 obj\n"
                f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
                f"/Resources << /Font << /F1 3 0 R >> >> /Contents {stream_id} 0 R >>\n"
                f"endobj\n"
            ).encode("ascii")
        )
        objects.append(
            f"{stream_id} 0 obj\n<< /Length {len(stream_data)} >>\nstream\n".encode("ascii")
            + stream_data
            + b"\nendstream\nendobj\n"
        )

    pdf = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objects:
        offsets.append(len(pdf))
        pdf.extend(obj)

    xref_pos = len(pdf)
    pdf.extend(f"xref\n0 {len(offsets)}\n0000000000 65535 f \n".encode("ascii"))
    for off in offsets[1:]:
        pdf.extend(f"{off:010d} 00000 n \n".encode("ascii"))
    pdf.extend(
        (
            f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\n"
            f"startxref\n{xref_pos}\n%%EOF\n"
        ).encode("ascii")
    )
    return bytes(pdf)
