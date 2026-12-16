from typing import Optional

from fastapi import APIRouter, Depends, File, Form, Response, UploadFile
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models import Message, User
from app.schemas import MultimodalResponse, TTSRequest, VoiceChatRequest
from app.services.activity_service import record_activity
from app.services.multimodal_service import (
    analyze_image_and_document,
    analyze_video_upload,
    synthesize_speech_bytes,
    transcribe_audio_upload,
)
from app.services.rag_service import generate_rag_answer_detailed
from app.utils.rate_limit import rate_limit
from app.utils.security import get_current_user

router = APIRouter(prefix="/api/multimodal", tags=["Multimodal AI"])

media_rate_limit = rate_limit("multimodal", lambda: settings.rate_limit_ai_per_min)


@router.post(
    "/analyze-image",
    response_model=MultimodalResponse,
    summary="Analyze an uploaded image alone or combined with an owned document",
    dependencies=[Depends(media_rate_limit)],
)
async def analyze_image_endpoint(
    file: UploadFile = File(...),
    question: str = Form(default="Describe and analyze this image."),
    document_id: Optional[str] = Form(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    result = await analyze_image_and_document(
        db=db,
        user_id=current_user.id,
        upload=file,
        question=question,
        document_id=document_id or None,
    )
    record_activity(
        db=db,
        user_id=current_user.id,
        action_type="multimodal",
        title=f"Analyzed image {result['media_info'].get('filename', '')}",
    )
    db.commit()
    return MultimodalResponse(**result)


@router.post(
    "/transcribe",
    response_model=MultimodalResponse,
    summary="Convert uploaded audio speech to text",
    dependencies=[Depends(media_rate_limit)],
)
async def transcribe_audio_endpoint(
    file: UploadFile = File(...),
    language: Optional[str] = Form(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    result = await transcribe_audio_upload(upload=file, language=language)
    record_activity(
        db=db,
        user_id=current_user.id,
        action_type="multimodal",
        title=f"Transcribed audio {result['media_info'].get('filename', '')}",
    )
    db.commit()
    return MultimodalResponse(**result)


@router.post(
    "/voice-chat",
    response_model=MultimodalResponse,
    summary="Voice-based conversational AI turn grounded in documents and memory",
    dependencies=[Depends(media_rate_limit)],
)
async def voice_chat_endpoint(
    payload: VoiceChatRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    history_msgs = [
        Message(
            conversation_id="voice-session",
            role=str(item.get("role", "user")),
            content=str(item.get("content", "")),
        )
        for item in payload.history
        if item.get("role") in {"user", "assistant"} and item.get("content")
    ]
    rag = await generate_rag_answer_detailed(
        db=db,
        user_id=current_user.id,
        question=payload.message,
        history_messages=history_msgs,
        document_id=payload.document_id or None,
        prompt_id="concise_executive",
        allow_extractive_fallback=payload.allow_extractive_fallback,
    )
    return MultimodalResponse(
        mode="voice_conversation",
        answer=rag.answer_text,
        media_info={"speech_ready": True},
        document_sources=rag.sources,
        model_used=rag.model_used,
        fallback_used=rag.fallback_used,
    )


@router.post(
    "/tts",
    summary="Synthesize speech audio (MP3 or WAV fallback) from text",
    dependencies=[Depends(media_rate_limit)],
)
async def text_to_speech_endpoint(
    payload: TTSRequest,
    _current_user: User = Depends(get_current_user),
):
    audio_bytes, media_type, fallback_used = await synthesize_speech_bytes(
        text=payload.text, voice=payload.voice
    )
    return Response(
        content=audio_bytes,
        media_type=media_type,
        headers={
            "X-TTS-Fallback": "true" if fallback_used else "false",
            "Content-Disposition": 'inline; filename="knowly_speech.'
            + ("wav" if media_type == "audio/wav" else "mp3")
            + '"',
        },
    )


@router.post(
    "/analyze-video",
    response_model=MultimodalResponse,
    summary="Analyze uploaded video metadata, transcript hints, and optional linked documents",
    dependencies=[Depends(media_rate_limit)],
)
async def analyze_video_endpoint(
    file: UploadFile = File(...),
    question: str = Form(default="Summarize this video."),
    transcript_hint: Optional[str] = Form(default=None),
    document_id: Optional[str] = Form(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    result = await analyze_video_upload(
        db=db,
        user_id=current_user.id,
        upload=file,
        question=question,
        transcript_hint=transcript_hint,
        document_id=document_id or None,
    )
    record_activity(
        db=db,
        user_id=current_user.id,
        action_type="multimodal",
        title=f"Analyzed video {result['media_info'].get('filename', '')}",
    )
    db.commit()
    return MultimodalResponse(**result)
