from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import PromptTemplate, User
from app.schemas import (
    PromptTemplateCreateRequest,
    PromptTemplateDeleteResponse,
    PromptTemplateListResponse,
    PromptTemplateOut,
    PromptTemplateUpdateRequest,
)
from app.services.activity_service import record_activity
from app.services.prompt_service import PRESET_BY_ID, list_prompts_for_user
from app.utils.security import get_current_user

router = APIRouter(prefix="/api/prompts", tags=["Prompts"])


@router.get(
    "",
    response_model=PromptTemplateListResponse,
    summary="List built-in prompt presets and custom user prompt templates",
)
def list_prompts(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    items = list_prompts_for_user(db, current_user.id)
    return PromptTemplateListResponse(
        total=len(items),
        prompts=[PromptTemplateOut(**item) for item in items],
    )


@router.post(
    "",
    response_model=PromptTemplateOut,
    status_code=status.HTTP_201_CREATED,
    summary="Create a custom reusable system prompt template",
)
def create_prompt_template(
    payload: PromptTemplateCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if payload.is_default:
        db.query(PromptTemplate).filter(
            PromptTemplate.user_id == current_user.id,
            PromptTemplate.is_default.is_(True),
        ).update({"is_default": False})

    now = datetime.now(timezone.utc)
    template = PromptTemplate(
        user_id=current_user.id,
        name=payload.name,
        description=payload.description,
        system_prompt=payload.system_prompt,
        temperature=payload.temperature,
        is_default=payload.is_default,
        created_at=now,
        updated_at=now,
    )
    db.add(template)
    record_activity(
        db=db,
        user_id=current_user.id,
        action_type="settings",
        title=f"Created prompt template: {payload.name}",
    )
    db.commit()
    db.refresh(template)

    return PromptTemplateOut(
        id=template.id,
        name=template.name,
        description=template.description,
        system_prompt=template.system_prompt,
        temperature=template.temperature,
        is_builtin=False,
        is_default=template.is_default,
        created_at=template.created_at,
        updated_at=template.updated_at,
    )


@router.patch(
    "/{prompt_id}",
    response_model=PromptTemplateOut,
    summary="Update a user-owned prompt template",
)
def update_prompt_template(
    prompt_id: str,
    payload: PromptTemplateUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if prompt_id in PRESET_BY_ID:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Built-in system presets cannot be modified.",
        )

    template = db.query(PromptTemplate).filter(PromptTemplate.id == prompt_id).first()
    if not template:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Prompt template '{prompt_id}' was not found.",
        )
    if template.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to edit this prompt template.",
        )

    if payload.name is not None:
        template.name = payload.name
    if payload.description is not None:
        template.description = payload.description
    if payload.system_prompt is not None:
        template.system_prompt = payload.system_prompt
    if payload.temperature is not None:
        template.temperature = payload.temperature
    if payload.is_default is not None:
        if payload.is_default:
            db.query(PromptTemplate).filter(
                PromptTemplate.user_id == current_user.id,
                PromptTemplate.id != template.id,
            ).update({"is_default": False})
        template.is_default = payload.is_default

    template.updated_at = datetime.now(timezone.utc)
    db.add(template)
    db.commit()
    db.refresh(template)

    return PromptTemplateOut(
        id=template.id,
        name=template.name,
        description=template.description,
        system_prompt=template.system_prompt,
        temperature=template.temperature,
        is_builtin=False,
        is_default=template.is_default,
        created_at=template.created_at,
        updated_at=template.updated_at,
    )


@router.delete(
    "/{prompt_id}",
    response_model=PromptTemplateDeleteResponse,
    summary="Delete a user-owned custom prompt template",
)
def delete_prompt_template(
    prompt_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if prompt_id in PRESET_BY_ID:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Built-in system presets cannot be deleted.",
        )

    template = db.query(PromptTemplate).filter(PromptTemplate.id == prompt_id).first()
    if not template:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Prompt template '{prompt_id}' was not found.",
        )
    if template.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to delete this prompt template.",
        )

    db.delete(template)
    db.commit()
    return PromptTemplateDeleteResponse(
        deleted=True,
        id=prompt_id,
        message=f"Deleted prompt template '{template.name}'.",
    )
