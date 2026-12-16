from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User, UserMemory
from app.schemas import (
    MemoryCreateRequest,
    MemoryInstructionsRequest,
    MemoryOut,
    MemoryStateResponse,
    MemoryUpdateRequest,
)
from app.services.activity_service import record_activity
from app.utils.security import get_current_user

router = APIRouter(prefix="/api/memory", tags=["Personal AI Memory"])


@router.get(
    "",
    response_model=MemoryStateResponse,
    summary="Retrieve user preferences, custom instructions, and personal AI memories",
)
def get_memory_state(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(UserMemory)
        .filter(UserMemory.user_id == current_user.id)
        .order_by(desc(UserMemory.updated_at))
        .all()
    )
    return MemoryStateResponse(
        custom_instructions=current_user.custom_instructions,
        preferences=current_user.preferences_json or {},
        total=len(rows),
        memories=rows,
    )


@router.put(
    "/instructions",
    response_model=MemoryStateResponse,
    summary="Save persistent custom instructions and personalization preferences",
)
def update_memory_instructions(
    payload: MemoryInstructionsRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if "custom_instructions" in payload.model_fields_set:
        current_user.custom_instructions = (
            payload.custom_instructions.strip()
            if payload.custom_instructions and payload.custom_instructions.strip()
            else None
        )
    if payload.preferences is not None:
        current_user.preferences_json = payload.preferences
    current_user.updated_at = datetime.now(timezone.utc)
    db.add(current_user)
    record_activity(
        db=db,
        user_id=current_user.id,
        action_type="settings",
        title="Updated personal AI instructions & preferences",
    )
    db.commit()
    db.refresh(current_user)
    return get_memory_state(current_user=current_user, db=db)


@router.post(
    "",
    response_model=MemoryOut,
    status_code=status.HTTP_201_CREATED,
    summary="Store a new personal memory fact or preference",
)
def create_memory_item(
    payload: MemoryCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    now = datetime.now(timezone.utc)
    item = UserMemory(
        user_id=current_user.id,
        category=payload.category,
        key=payload.key.strip(),
        content=payload.content.strip(),
        enabled=payload.enabled,
        created_at=now,
        updated_at=now,
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


@router.patch(
    "/{memory_id}",
    response_model=MemoryOut,
    summary="Update or enable/disable a personal memory item (privacy control)",
)
def update_memory_item(
    memory_id: str,
    payload: MemoryUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    item = db.query(UserMemory).filter(UserMemory.id == memory_id).first()
    if not item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Memory item not found.")
    if item.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Permission denied.")

    if payload.category is not None:
        item.category = payload.category
    if payload.key is not None:
        item.key = payload.key.strip()
    if payload.content is not None:
        item.content = payload.content.strip()
    if payload.enabled is not None:
        item.enabled = payload.enabled
    item.updated_at = datetime.now(timezone.utc)
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


@router.delete(
    "/{memory_id}",
    summary="Delete a single personal memory entry",
)
def delete_memory_item(
    memory_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    item = db.query(UserMemory).filter(UserMemory.id == memory_id).first()
    if not item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Memory item not found.")
    if item.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Permission denied.")
    db.delete(item)
    db.commit()
    return {"deleted": True, "id": memory_id}


@router.delete(
    "",
    summary="Clear all stored personal memories and instructions for privacy",
)
def clear_all_memories(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    deleted_count = db.query(UserMemory).filter(UserMemory.user_id == current_user.id).delete()
    current_user.custom_instructions = None
    current_user.preferences_json = {}
    db.add(current_user)
    db.commit()
    return {"cleared": True, "deleted_count": deleted_count}
