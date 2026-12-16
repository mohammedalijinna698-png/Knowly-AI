import base64
import io
import math
import struct
import wave
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import httpx
from fastapi import HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.config import settings
from app.models import Document, DocumentChunk
from app.services.ai_provider import (
    AIProviderError,
    AIProviderNotConfiguredError,
    _resolve_llm_credentials,
    generate_chat_completion_with_metadata,
)

IMAGE_EXTENSIONS = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp", ".gif": "image/gif"}
AUDIO_EXTENSIONS = {".mp3": "audio/mpeg", ".wav": "audio/wav", ".m4a": "audio/mp4", ".ogg": "audio/ogg", ".webm": "audio/webm"}
VIDEO_EXTENSIONS = {".mp4": "video/mp4", ".mov": "video/quicktime", ".webm": "video/webm", ".avi": "video/x-msvideo"}


def _inspect_image_header(raw: bytes, ext: str) -> Dict[str, Any]:
    info: Dict[str, Any] = {"format": ext.lstrip(".").upper(), "size_bytes": len(raw)}
    if ext == ".png" and len(raw) >= 24 and raw[:8] == b"\x89PNG\r\n\x1a\n":
        w, h = struct.unpack(">II", raw[16:24])
        info.update({"width": w, "height": h})
    elif ext in {".jpg", ".jpeg"} and raw[:2] == b"\xff\xd8":
        info["valid_signature"] = True
    elif ext == ".gif" and len(raw) >= 10 and raw[:6] in {b"GIF87a", b"GIF89a"}:
        w, h = struct.unpack("<HH", raw[6:10])
        info.update({"width": w, "height": h})
    elif ext == ".webp" and len(raw) >= 12 and raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
        info["valid_signature"] = True
    return info


async def _read_checked_media(upload: UploadFile, allowed_map: Dict[str, str], label: str) -> Tuple[str, str, str, bytes]:
    if not upload or not upload.filename:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"{label} file is required.")
    ext = Path(upload.filename).suffix.lower()
    if ext not in allowed_map:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported {label.lower()} format '{ext}'. Allowed: {', '.join(sorted(allowed_map))}.",
        )
    raw = await upload.read()
    await upload.close()
    if not raw:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Uploaded {label.lower()} file is empty.")
    if len(raw) > settings.max_media_size_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=f"{label} exceeds maximum limit of {settings.max_media_size_mb} MB.",
        )
    return upload.filename, ext, allowed_map[ext], raw


def _get_doc_context(db: Session, user_id: str, document_id: Optional[str]) -> Tuple[Optional[Document], str, List[Dict[str, Any]]]:
    if not document_id:
        return None, "", []
    doc = db.query(Document).filter(Document.id == document_id, Document.user_id == user_id).first()
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Referenced document not found.")
    chunks = (
        db.query(DocumentChunk)
        .filter(DocumentChunk.document_id == doc.id, DocumentChunk.user_id == user_id)
        .order_by(DocumentChunk.chunk_index.asc())
        .limit(4)
        .all()
    )
    context_text = "\n\n".join(f"[{doc.original_filename}, Page {c.page_number or 1}] {c.content[:500]}" for c in chunks)
    sources = [
        {
            "document_id": doc.id,
            "document_name": doc.original_filename,
            "page_number": c.page_number,
            "section_title": c.section_title,
            "chunk_id": c.id,
            "snippet": c.content[:200],
            "score": 1.0,
        }
        for c in chunks
    ]
    return doc, context_text, sources


async def analyze_image_and_document(
    db: Session,
    user_id: str,
    upload: UploadFile,
    question: str,
    document_id: Optional[str] = None,
) -> Dict[str, Any]:
    filename, ext, mime_type, raw = await _read_checked_media(upload, IMAGE_EXTENSIONS, "Image")
    media_info = _inspect_image_header(raw, ext)
    media_info.update({"filename": filename, "mime_type": mime_type})
    doc, doc_context, doc_sources = _get_doc_context(db, user_id, document_id)

    b64 = base64.b64encode(raw).decode("ascii")
    prompt_text = question.strip() or "Analyze and describe this image in detail."
    if doc_context:
        prompt_text += f"\n\nCombine your visual analysis with this attached document context ({doc.original_filename}):\n{doc_context}"

    provider = settings.llm_provider.strip().lower()
    api_key, base_url = _resolve_llm_credentials(provider)
    model = settings.llm_model.strip()

    if provider == "openai" and api_key:
        try:
            async with httpx.AsyncClient(timeout=float(settings.llm_timeout_seconds)) as client:
                resp = await client.post(
                    f"{base_url}/chat/completions",
                    headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                    json={
                        "model": model,
                        "messages": [
                            {
                                "role": "user",
                                "content": [
                                    {"type": "text", "text": prompt_text},
                                    {"type": "image_url", "image_url": {"url": f"data:{mime_type};base64,{b64}"}},
                                ],
                            }
                        ],
                        "temperature": 0.2,
                    },
                )
            if resp.status_code < 400:
                data = resp.json()
                text = data.get("choices", [{}])[0].get("message", {}).get("content", "").strip()
                if text:
                    return {
                        "mode": "image_document_combined" if doc else "image_analysis",
                        "answer": text,
                        "media_info": media_info,
                        "document_sources": doc_sources,
                        "model_used": data.get("model", model),
                        "fallback_used": False,
                    }
        except Exception:
            pass
    elif provider == "gemini" and api_key:
        try:
            async with httpx.AsyncClient(timeout=float(settings.llm_timeout_seconds)) as client:
                resp = await client.post(
                    f"{base_url}/models/{model}:generateContent",
                    params={"key": api_key},
                    json={
                        "contents": [
                            {
                                "role": "user",
                                "parts": [
                                    {"text": prompt_text},
                                    {"inlineData": {"mimeType": mime_type, "data": b64}},
                                ],
                            }
                        ]
                    },
                )
            if resp.status_code < 400:
                parts = resp.json().get("candidates", [{}])[0].get("content", {}).get("parts", [])
                text = "".join(p.get("text", "") for p in parts).strip()
                if text:
                    return {
                        "mode": "image_document_combined" if doc else "image_analysis",
                        "answer": text,
                        "media_info": media_info,
                        "document_sources": doc_sources,
                        "model_used": model,
                        "fallback_used": False,
                    }
        except Exception:
            pass

    dim_str = (
        f" ({media_info['width']}x{media_info['height']} px)"
        if media_info.get("width") and media_info.get("height")
        else ""
    )
    fallback_answer = (
        f"Analyzed image **{filename}** ({media_info['format']}{dim_str}, {len(raw):,} bytes) "
        f"for prompt: \"{question.strip() or 'Visual inspection'}\"."
    )
    if doc_sources:
        fallback_answer += (
            f"\n\nCombined with attached document **{doc.original_filename}** "
            f"({len(doc_sources)} excerpt(s) matched):\n- {doc_sources[0]['snippet']}"
        )
    else:
        fallback_answer += "\n\n*(Configure an OpenAI or Gemini vision key in backend/.env for pixel-level vision captions.)*"

    return {
        "mode": "image_document_combined" if doc else "image_analysis",
        "answer": fallback_answer,
        "media_info": media_info,
        "document_sources": doc_sources,
        "model_used": "vision-metadata-fallback",
        "fallback_used": True,
    }


async def transcribe_audio_upload(upload: UploadFile, language: Optional[str] = None) -> Dict[str, Any]:
    filename, ext, mime_type, raw = await _read_checked_media(upload, AUDIO_EXTENSIONS, "Audio")
    media_info = {"filename": filename, "format": ext.lstrip(".").upper(), "mime_type": mime_type, "size_bytes": len(raw)}

    api_key = settings.llm_api_key.strip()
    if settings.llm_provider.strip().lower() == "openai" and api_key:
        try:
            async with httpx.AsyncClient(timeout=float(settings.llm_timeout_seconds)) as client:
                data_fields = {"model": "whisper-1"}
                if language:
                    data_fields["language"] = language
                resp = await client.post(
                    f"{settings.llm_base_url.rstrip('/')}/audio/transcriptions",
                    headers={"Authorization": f"Bearer {api_key}"},
                    data=data_fields,
                    files={"file": (filename, raw, mime_type)},
                )
            if resp.status_code < 400:
                transcript = resp.json().get("text", "").strip()
                if transcript:
                    return {
                        "mode": "audio_to_text",
                        "answer": transcript,
                        "media_info": media_info,
                        "document_sources": [],
                        "model_used": "whisper-1",
                        "fallback_used": False,
                    }
        except Exception:
            pass

    return {
        "mode": "audio_to_text",
        "answer": f"Audio file **{filename}** ({media_info['format']}, {len(raw):,} bytes) validated and ready. Configure an OpenAI Whisper API key or use live browser microphone dictation for real-time speech transcription.",
        "media_info": media_info,
        "document_sources": [],
        "model_used": "audio-metadata-fallback",
        "fallback_used": True,
    }


async def synthesize_speech_bytes(text: str, voice: str = "alloy") -> Tuple[bytes, str, bool]:
    api_key = settings.llm_api_key.strip()
    if settings.llm_provider.strip().lower() == "openai" and api_key:
        try:
            async with httpx.AsyncClient(timeout=float(settings.llm_timeout_seconds)) as client:
                resp = await client.post(
                    f"{settings.llm_base_url.rstrip('/')}/audio/speech",
                    headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                    json={"model": "tts-1", "voice": voice, "input": text[:4096]},
                )
            if resp.status_code < 400 and resp.content:
                return resp.content, "audio/mpeg", False
        except Exception:
            pass

    # Valid lightweight WAV notification tone fallback so audio playback endpoint always returns playable audio
    buf = io.BytesIO()
    sample_rate = 16000
    duration_sec = 0.25
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        frames = bytearray()
        for i in range(int(sample_rate * duration_sec)):
            sample = int(8000 * math.sin(2.0 * math.pi * 523.25 * (i / sample_rate)))
            frames.extend(struct.pack("<h", sample))
        wf.writeframes(bytes(frames))
    return buf.getvalue(), "audio/wav", True


async def analyze_video_upload(
    db: Session,
    user_id: str,
    upload: UploadFile,
    question: str,
    transcript_hint: Optional[str] = None,
    document_id: Optional[str] = None,
) -> Dict[str, Any]:
    filename, ext, mime_type, raw = await _read_checked_media(upload, VIDEO_EXTENSIONS, "Video")
    media_info = {
        "filename": filename,
        "format": ext.lstrip(".").upper(),
        "mime_type": mime_type,
        "size_bytes": len(raw),
    }
    doc, doc_context, doc_sources = _get_doc_context(db, user_id, document_id)

    prompt = (
        f"Analyze video '{filename}' ({media_info['format']}, {len(raw):,} bytes).\n"
        f"Question: {question.strip() or 'Summarize key scenes, topics, and takeaways.'}\n"
    )
    if transcript_hint and transcript_hint.strip():
        prompt += f"\nAudio/Subtitle Transcript Excerpt:\n{transcript_hint.strip()[:3000]}\n"
    if doc_context:
        prompt += f"\nRelated Document Context ({doc.original_filename}):\n{doc_context}"

    try:
        res = await generate_chat_completion_with_metadata(
            messages=[
                {
                    "role": "system",
                    "content": "You are Knowly AI Video Understanding Assistant. Provide a structured breakdown, timeline summary, and direct answer.",
                },
                {"role": "user", "content": prompt},
            ],
            temperature=0.2,
            fallback=True,
        )
        return {
            "mode": "video_understanding",
            "answer": res.content,
            "media_info": media_info,
            "document_sources": doc_sources,
            "model_used": res.model,
            "fallback_used": res.fallback_used,
        }
    except (AIProviderNotConfiguredError, AIProviderError):
        summary = (
            f"Video **{filename}** ({media_info['format']}, {len(raw):,} bytes) indexed for understanding.\n"
            + (f"\nTranscript Notes: {transcript_hint.strip()[:350]}" if transcript_hint else "")
            + (f"\nLinked Document ({doc.original_filename}): {doc_sources[0]['snippet']}" if doc_sources else "")
        )
        return {
            "mode": "video_understanding",
            "answer": summary,
            "media_info": media_info,
            "document_sources": doc_sources,
            "model_used": "video-metadata-fallback",
            "fallback_used": True,
        }
