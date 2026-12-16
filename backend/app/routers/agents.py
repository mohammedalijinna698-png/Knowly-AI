from datetime import datetime, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models import AgentTask, Document, User
from app.schemas import AgentRunRequest, AgentTaskListResponse, AgentTaskOut
from app.services.activity_service import record_activity
from app.services.agent_service import (
    execute_agent_workflow,
    run_agent_task_background,
)
from app.utils.rate_limit import rate_limit
from app.utils.security import get_current_user

router = APIRouter(prefix="/api/agents", tags=["AI Agents"])

agent_rate_limit = rate_limit("agents", lambda: settings.rate_limit_ai_per_min)


@router.post(
    "/run",
    response_model=AgentTaskOut,
    summary="Execute a multi-step AI agent synchronously or via background worker",
    dependencies=[Depends(agent_rate_limit)],
)
async def run_agent_task(
    payload: AgentRunRequest,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    clean_doc_id = (
        payload.document_id.strip()
        if payload.document_id and payload.document_id.strip() and payload.document_id.strip().lower() != "all"
        else None
    )
    if clean_doc_id:
        owned_doc = (
            db.query(Document)
            .filter(Document.id == clean_doc_id, Document.user_id == current_user.id)
            .first()
        )
        if not owned_doc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Selected document was not found.",
            )

    task = AgentTask(
        user_id=current_user.id,
        agent_type=payload.agent_type,
        goal=payload.goal.strip(),
        status="queued" if payload.run_in_background else "running",
        steps_json=[],
        result_text="",
        created_at=datetime.now(timezone.utc),
    )
    db.add(task)
    record_activity(
        db=db,
        user_id=current_user.id,
        action_type="agent",
        title=f"Started {payload.agent_type} agent: {payload.goal[:60]}",
    )
    db.commit()
    db.refresh(task)

    if payload.run_in_background:
        background_tasks.add_task(
            run_agent_task_background,
            task.id,
            clean_doc_id,
            payload.allow_extractive_fallback,
        )
        return task

    await execute_agent_workflow(
        db=db,
        task=task,
        document_id=clean_doc_id,
        allow_extractive_fallback=payload.allow_extractive_fallback,
    )
    db.commit()
    db.refresh(task)
    return task


@router.get(
    "/tasks",
    response_model=AgentTaskListResponse,
    summary="List agent task execution history for the authenticated user",
)
def list_agent_tasks(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    tasks = (
        db.query(AgentTask)
        .filter(AgentTask.user_id == current_user.id)
        .order_by(desc(AgentTask.created_at))
        .all()
    )
    return AgentTaskListResponse(total=len(tasks), tasks=tasks)


@router.get(
    "/tasks/{task_id}",
    response_model=AgentTaskOut,
    summary="Get step-by-step execution status for a specific agent task",
)
def get_agent_task(
    task_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    task = db.query(AgentTask).filter(AgentTask.id == task_id).first()
    if not task:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Agent task not found.")
    if task.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Permission denied.")
    return task


@router.delete("/tasks/{task_id}", summary="Delete an agent task from history")
def delete_agent_task(
    task_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    task = db.query(AgentTask).filter(AgentTask.id == task_id).first()
    if not task:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Agent task not found.")
    if task.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Permission denied.")
    db.delete(task)
    db.commit()
    return {"deleted": True, "id": task_id}
