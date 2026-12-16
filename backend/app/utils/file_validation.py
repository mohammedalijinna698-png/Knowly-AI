import os
import re
import uuid
from pathlib import Path
from typing import Tuple

from fastapi import HTTPException, UploadFile, status

from app.config import settings

ALLOWED_EXTENSIONS = {
    ".pdf": ("PDF", "application/pdf"),
    ".docx": (
        "DOCX",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ),
    ".xlsx": (
        "XLSX",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ),
    ".xlsm": (
        "XLSX",
        "application/vnd.ms-excel.sheet.macroEnabled.12",
    ),
    ".csv": ("CSV", "text/csv"),
    ".txt": ("TXT", "text/plain"),
}

CHUNK_SIZE = 1024 * 1024  # 1 MB


def sanitize_filename(raw_name: str) -> str:
    """Strip directory paths and unsafe characters while preserving extension."""
    base = Path(raw_name).name.strip()
    cleaned = re.sub(r"[^A-Za-z0-9._-]", "_", base)
    return cleaned[:200] if cleaned else "document"


def validate_file_header(ext: str, head_bytes: bytes) -> None:
    """Perform lightweight signature checks for PDF, DOCX, XLSX, CSV, and TXT files."""
    if ext == ".pdf":
        if not head_bytes.lstrip().startswith(b"%PDF-"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid PDF file content: missing %PDF- header.",
            )
    elif ext in {".docx", ".xlsx", ".xlsm"}:
        if not (
            head_bytes.startswith(b"PK\x03\x04")
            or head_bytes.startswith(b"PK\x05\x06")
        ):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid {ext.lstrip('.').upper()} file content: expected ZIP container signature.",
            )
    elif ext in {".txt", ".csv"}:
        if b"\x00" in head_bytes:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid {ext.lstrip('.').upper()} file content: binary null bytes detected.",
            )


async def save_validated_upload(
    upload: UploadFile,
) -> Tuple[str, str, str, str, int, Path]:
    """Validate and stream an uploaded file into the configured uploads directory.

    Returns:
        (doc_id, original_filename, stored_filename, file_type, size_bytes, saved_path)
    """
    if not upload or not upload.filename:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="A file with a valid filename is required.",
        )

    original_filename = sanitize_filename(upload.filename)
    ext = Path(original_filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported file type. Only PDF, DOCX, XLSX, CSV, and TXT files are allowed.",
        )

    file_type, default_mime = ALLOWED_EXTENSIONS[ext]
    doc_id = str(uuid.uuid4())
    stored_filename = f"{doc_id}_{original_filename}"

    upload_dir = settings.upload_path
    upload_dir.mkdir(parents=True, exist_ok=True)
    target_path = (upload_dir / stored_filename).resolve()

    if target_path.parent != upload_dir.resolve():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid upload target path.",
        )

    total_bytes = 0
    first_chunk = True

    try:
        with open(target_path, "wb") as out_file:
            while True:
                chunk = await upload.read(CHUNK_SIZE)
                if not chunk:
                    break

                if first_chunk:
                    validate_file_header(ext, chunk[:1024])
                    first_chunk = False

                total_bytes += len(chunk)
                if total_bytes > settings.max_file_size_bytes:
                    raise HTTPException(
                        status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                        detail=f"File exceeds the maximum allowed size of {settings.max_file_size_mb} MB.",
                    )

                out_file.write(chunk)

        if total_bytes == 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Uploaded file is empty (0 bytes).",
            )
    except Exception:
        if target_path.exists():
            os.remove(target_path)
        raise
    finally:
        await upload.close()

    mime_type = upload.content_type or default_mime
    return (
        doc_id,
        original_filename,
        stored_filename,
        file_type,
        total_bytes,
        target_path,
    )


def remove_uploaded_file(storage_path: str) -> None:
    """Delete an uploaded file if it resides safely inside UPLOAD_DIR."""
    upload_dir = settings.upload_path.resolve()
    target = Path(storage_path).resolve()
    if target.parent == upload_dir and target.exists() and target.is_file():
        target.unlink()
