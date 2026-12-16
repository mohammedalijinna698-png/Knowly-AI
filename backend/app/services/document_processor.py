import csv
import io
import logging
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional, Tuple
from zipfile import BadZipFile

import docx
import openpyxl
from pypdf import PdfReader
from pypdf.errors import PdfReadError
from sqlalchemy.orm import Session

from app.config import settings
from app.models import Document, DocumentChunk
from app.services.ai_provider import (
    AIProviderError,
    AIProviderNotConfiguredError,
    generate_embeddings,
)

logger = logging.getLogger("knowly_ai.document_processor")


class DocumentExtractionError(Exception):
    """Raised when a file is corrupted, encrypted, or yields no extractable text."""


@dataclass
class ExtractedSegment:
    page_number: Optional[int]
    section_title: Optional[str]
    text: str


@dataclass
class ChunkPayload:
    chunk_index: int
    page_number: Optional[int]
    section_title: Optional[str]
    content: str
    token_estimate: int


def _clean_text(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _extract_pdf(file_path: Path) -> Tuple[List[ExtractedSegment], int]:
    try:
        reader = PdfReader(str(file_path))
        if reader.is_encrypted:
            decrypt_status = reader.decrypt("")
            if decrypt_status == 0:
                raise DocumentExtractionError(
                    "PDF file is password-protected and cannot be processed."
                )

        page_count = len(reader.pages)
        if page_count == 0:
            raise DocumentExtractionError("PDF document contains no pages.")

        segments: List[ExtractedSegment] = []
        for idx, page in enumerate(reader.pages, start=1):
            raw_text = page.extract_text() or ""
            cleaned = _clean_text(raw_text)
            if cleaned:
                segments.append(
                    ExtractedSegment(
                        page_number=idx,
                        section_title=f"Page {idx}",
                        text=cleaned,
                    )
                )

        if not segments:
            raise DocumentExtractionError(
                "No readable text could be extracted from this PDF (it may be scanned or image-only)."
            )
        return segments, page_count
    except DocumentExtractionError:
        raise
    except (PdfReadError, ValueError, KeyError, OSError, Exception) as exc:
        raise DocumentExtractionError(
            f"Unable to parse PDF file (corrupted or unsupported PDF structure): {exc}"
        ) from exc


def _extract_docx(file_path: Path) -> Tuple[List[ExtractedSegment], Optional[int]]:
    try:
        doc = docx.Document(str(file_path))
    except (BadZipFile, ValueError, OSError, Exception) as exc:
        raise DocumentExtractionError(
            f"Unable to parse DOCX file (corrupted or invalid Word document): {exc}"
        ) from exc

    segments: List[ExtractedSegment] = []
    current_section: Optional[str] = None
    buffer: List[str] = []

    def flush_buffer():
        if buffer:
            joined = _clean_text("\n".join(buffer))
            if joined:
                segments.append(
                    ExtractedSegment(
                        page_number=None,
                        section_title=current_section,
                        text=joined,
                    )
                )
            buffer.clear()

    for para in doc.paragraphs:
        text = para.text.strip()
        if not text:
            continue
        style_name = (para.style.name if para.style else "") or ""
        if style_name.lower().startswith("heading"):
            flush_buffer()
            current_section = text[:255]
        else:
            buffer.append(text)

    for table in doc.tables:
        for row in table.rows:
            cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
            if cells:
                buffer.append(" | ".join(cells))

    flush_buffer()

    if not segments:
        raise DocumentExtractionError("DOCX file contains no extractable text.")

    # Approximate page numbers (~350 words per page) when DOCX has no explicit page breaks
    total_words = sum(len(seg.text.split()) for seg in segments)
    estimated_pages = max(1, (total_words + 349) // 350)
    return segments, estimated_pages


def _extract_txt(file_path: Path) -> Tuple[List[ExtractedSegment], Optional[int]]:
    raw_bytes = file_path.read_bytes()
    if b"\x00" in raw_bytes:
        raise DocumentExtractionError("TXT file appears corrupted (binary null bytes detected).")

    decoded: Optional[str] = None
    for encoding in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            decoded = raw_bytes.decode(encoding)
            break
        except UnicodeDecodeError:
            continue

    if decoded is None:
        raise DocumentExtractionError("Unable to decode TXT file with supported text encodings.")

    cleaned = _clean_text(decoded)
    if not cleaned:
        raise DocumentExtractionError("TXT file contains no readable text.")

    segments: List[ExtractedSegment] = []
    current_section: Optional[str] = None
    buffer: List[str] = []

    for line in cleaned.split("\n"):
        stripped = line.strip()
        if stripped.startswith("#"):
            if buffer:
                body = _clean_text("\n".join(buffer))
                if body:
                    segments.append(
                        ExtractedSegment(
                            page_number=None,
                            section_title=current_section,
                            text=body,
                        )
                    )
                buffer.clear()
            current_section = stripped.lstrip("#").strip()[:255] or current_section
        else:
            buffer.append(line)

    if buffer:
        body = _clean_text("\n".join(buffer))
        if body:
            segments.append(
                ExtractedSegment(
                    page_number=None,
                    section_title=current_section,
                    text=body,
                )
            )

    if not segments:
        segments.append(ExtractedSegment(page_number=None, section_title=None, text=cleaned))

    word_count = len(cleaned.split())
    estimated_pages = max(1, (word_count + 399) // 400)
    return segments, estimated_pages


def _extract_xlsx(file_path: Path) -> Tuple[List[ExtractedSegment], int]:
    """Extract sheets, headers, row values, and column analytics from Excel (.xlsx) workbooks."""
    try:
        workbook = openpyxl.load_workbook(str(file_path), read_only=True, data_only=True)
    except (BadZipFile, ValueError, OSError, Exception) as exc:
        raise DocumentExtractionError(
            f"Unable to parse XLSX file (corrupted or invalid Excel workbook): {exc}"
        ) from exc

    try:
        segments: List[ExtractedSegment] = []
        sheet_names = workbook.sheetnames or []
        if not sheet_names:
            raise DocumentExtractionError("Excel workbook contains no sheets.")

        for sheet_idx, sheet_name in enumerate(sheet_names, start=1):
            ws = workbook[sheet_name]
            rows_data: List[List[str]] = []
            for raw_row in ws.iter_rows(values_only=True):
                cells = [
                    str(cell).strip() if cell is not None else ""
                    for cell in raw_row
                ]
                if any(cells):
                    rows_data.append(cells)

            if not rows_data:
                continue

            headers = rows_data[0]
            data_rows = rows_data[1:] if len(rows_data) > 1 else []
            lines = [
                f"Worksheet: {sheet_name} ({len(data_rows)} data row(s), {len(headers)} column(s))",
                "Columns: " + " | ".join(h or f"Column {i + 1}" for i, h in enumerate(headers)),
            ]
            for row_num, row_vals in enumerate(data_rows, start=1):
                pairs = []
                for col_idx, val in enumerate(row_vals):
                    if not val:
                        continue
                    col_name = (
                        headers[col_idx]
                        if col_idx < len(headers) and headers[col_idx]
                        else f"Col {col_idx + 1}"
                    )
                    pairs.append(f"{col_name}={val}")
                if pairs:
                    lines.append(f"Row {row_num}: " + " | ".join(pairs))

            body = _clean_text("\n".join(lines))
            if body:
                segments.append(
                    ExtractedSegment(
                        page_number=sheet_idx,
                        section_title=f"Sheet: {sheet_name}"[:255],
                        text=body,
                    )
                )

        if not segments:
            raise DocumentExtractionError("Excel workbook contains no extractable cell values.")
        return segments, len(sheet_names)
    finally:
        workbook.close()


def _extract_csv(file_path: Path) -> Tuple[List[ExtractedSegment], int]:
    """Extract tabular headers and rows from a CSV file."""
    raw_bytes = file_path.read_bytes()
    if b"\x00" in raw_bytes:
        raise DocumentExtractionError("CSV file appears corrupted (binary null bytes detected).")

    decoded: Optional[str] = None
    for encoding in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            decoded = raw_bytes.decode(encoding)
            break
        except UnicodeDecodeError:
            continue

    if decoded is None:
        raise DocumentExtractionError("Unable to decode CSV file with supported text encodings.")

    reader = csv.reader(io.StringIO(decoded))
    rows_data = [[c.strip() for c in row] for row in reader if any(c.strip() for c in row)]
    if not rows_data:
        raise DocumentExtractionError("CSV file contains no readable rows.")

    headers = rows_data[0]
    data_rows = rows_data[1:]
    lines = [
        f"CSV Table ({len(data_rows)} data row(s), {len(headers)} column(s))",
        "Columns: " + " | ".join(h or f"Column {i + 1}" for i, h in enumerate(headers)),
    ]
    for row_num, row_vals in enumerate(data_rows, start=1):
        pairs = []
        for col_idx, val in enumerate(row_vals):
            if not val:
                continue
            col_name = (
                headers[col_idx]
                if col_idx < len(headers) and headers[col_idx]
                else f"Col {col_idx + 1}"
            )
            pairs.append(f"{col_name}={val}")
        if pairs:
            lines.append(f"Row {row_num}: " + " | ".join(pairs))

    cleaned = _clean_text("\n".join(lines))
    return [ExtractedSegment(page_number=1, section_title="CSV Table", text=cleaned)], 1


def extract_document_segments(
    file_path: Path, file_type: str
) -> Tuple[List[ExtractedSegment], Optional[int]]:
    normalized = file_type.strip().upper()
    if normalized == "PDF":
        return _extract_pdf(file_path)
    if normalized == "DOCX":
        return _extract_docx(file_path)
    if normalized == "XLSX":
        return _extract_xlsx(file_path)
    if normalized == "CSV":
        return _extract_csv(file_path)
    if normalized == "TXT":
        return _extract_txt(file_path)
    raise DocumentExtractionError(f"Unsupported document type '{file_type}'.")


def _split_long_block(text: str, max_chars: int, overlap: int) -> List[str]:
    if len(text) <= max_chars:
        return [text]

    sentences = re.split(r"(?<=[.!?])\s+|\n+", text)
    chunks: List[str] = []
    current = ""

    for sentence in sentences:
        sentence = sentence.strip()
        if not sentence:
            continue

        if len(sentence) > max_chars:
            # Hard-split oversized single sentences with overlap
            if current:
                chunks.append(current.strip())
                current = ""
            step = max(1, max_chars - overlap)
            for start in range(0, len(sentence), step):
                part = sentence[start : start + max_chars].strip()
                if part:
                    chunks.append(part)
            continue

        candidate = f"{current} {sentence}".strip() if current else sentence
        if len(candidate) <= max_chars:
            current = candidate
        else:
            if current:
                chunks.append(current.strip())
            tail = current[-overlap:].strip() if overlap > 0 and current else ""
            current = f"{tail} {sentence}".strip() if tail else sentence
            if len(current) > max_chars:
                current = sentence

    if current:
        chunks.append(current.strip())
    return chunks


def chunk_segments(
    segments: List[ExtractedSegment],
    chunk_size: int = settings.chunk_size_chars,
    chunk_overlap: int = settings.chunk_overlap_chars,
) -> List[ChunkPayload]:
    """Split extracted segments into overlapping, page-aware chunks."""
    chunks: List[ChunkPayload] = []
    idx = 0
    overlap = min(chunk_overlap, max(0, chunk_size // 2))

    for seg in segments:
        paragraphs = [p.strip() for p in seg.text.split("\n\n") if p.strip()]
        buffer = ""

        for para in paragraphs:
            candidate = f"{buffer}\n\n{para}".strip() if buffer else para
            if len(candidate) <= chunk_size:
                buffer = candidate
            else:
                if buffer:
                    for piece in _split_long_block(buffer, chunk_size, overlap):
                        chunks.append(
                            ChunkPayload(
                                chunk_index=idx,
                                page_number=seg.page_number,
                                section_title=seg.section_title,
                                content=piece,
                                token_estimate=max(1, (len(piece.split()) * 4) // 3),
                            )
                        )
                        idx += 1
                    tail = buffer[-overlap:].strip() if overlap > 0 else ""
                    buffer = f"{tail}\n\n{para}".strip() if tail and len(tail) + len(para) + 2 <= chunk_size else para
                else:
                    buffer = para

                if len(buffer) > chunk_size:
                    for piece in _split_long_block(buffer, chunk_size, overlap):
                        chunks.append(
                            ChunkPayload(
                                chunk_index=idx,
                                page_number=seg.page_number,
                                section_title=seg.section_title,
                                content=piece,
                                token_estimate=max(1, (len(piece.split()) * 4) // 3),
                            )
                        )
                        idx += 1
                    buffer = ""

        if buffer:
            for piece in _split_long_block(buffer, chunk_size, overlap):
                chunks.append(
                    ChunkPayload(
                        chunk_index=idx,
                        page_number=seg.page_number,
                        section_title=seg.section_title,
                        content=piece,
                        token_estimate=max(1, (len(piece.split()) * 4) // 3),
                    )
                )
                idx += 1

    return chunks


async def process_document_record(
    db: Session,
    document: Document,
    user_id: str,
) -> Document:
    """Extract text, chunk it, generate embeddings, and persist DocumentChunks."""
    document.processing_status = "processing"
    document.processing_error = None
    db.flush()

    segments, page_count = extract_document_segments(
        Path(document.storage_path), document.file_type
    )
    chunk_payloads = chunk_segments(segments)
    word_count = sum(len(seg.text.split()) for seg in segments)

    document.page_count = page_count
    document.word_count = word_count

    # Clear existing chunks if reprocessing
    db.query(DocumentChunk).filter(DocumentChunk.document_id == document.id).delete()

    embeddings: Optional[List[List[float]]] = None
    embedding_error: Optional[str] = None
    embedding_not_configured = False
    try:
        embeddings = await generate_embeddings([c.content for c in chunk_payloads])
    except AIProviderNotConfiguredError as exc:
        embedding_not_configured = True
        embedding_error = str(exc)
    except AIProviderError as exc:
        embedding_error = str(exc)

    for i, item in enumerate(chunk_payloads):
        db.add(
            DocumentChunk(
                document_id=document.id,
                user_id=user_id,
                chunk_index=item.chunk_index,
                page_number=item.page_number,
                section_title=item.section_title,
                content=item.content,
                token_estimate=item.token_estimate,
                embedding=embeddings[i] if embeddings else None,
            )
        )

    document.chunk_count = len(chunk_payloads)
    if embedding_not_configured:
        logger.info(
            "Document %s extracted (%s chunks); embeddings skipped (provider unconfigured).",
            document.id,
            len(chunk_payloads),
        )
        document.processing_status = "completed"
        document.processing_error = None
        document.processed_at = datetime.now(timezone.utc)
    elif embedding_error:
        logger.warning(
            "Document %s embedding generation failed: %s",
            document.id,
            embedding_error,
        )
        document.processing_status = "failed"
        document.processing_error = (
            f"Text extracted and chunked ({len(chunk_payloads)} chunks), "
            f"but embedding generation failed: {embedding_error}"
        )
    else:
        logger.info(
            "Document %s processed completely (%s chunks with embeddings).",
            document.id,
            len(chunk_payloads),
        )
        document.processing_status = "completed"
        document.processing_error = None
        document.processed_at = datetime.now(timezone.utc)

    db.add(document)
    db.flush()
    return document
