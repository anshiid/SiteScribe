import json

from fastapi import APIRouter, HTTPException, Request
from sqlalchemy import delete, select

from app.api.deps import CurrentUser, DbSession
from app.core.rate_limit import limiter
from app.core.timeutil import utcnow
from app.db.models import AgentAction, ChatMessage, ChatSession, Workspace
from app.llm.router import AllProvidersFailed, ExternalAIDisabled, external_available
from app.schemas.agent import (
    ActionOut,
    ChatRequest,
    ChatResponse,
    ClearRequest,
    MessageOut,
    SessionOut,
    StepOut,
)
from app.services.access import get_accessible_project
from app.services.agent.runner import run_agent
from app.services.agent.tools import ToolContext, ToolError, apply

router = APIRouter(prefix="/projects/{project_id}/agent", tags=["agent"])


def _action_out(action: AgentAction) -> ActionOut:
    return ActionOut(
        id=action.id,
        tool=action.tool,
        description=action.description,
        status=action.status,
        arguments=json.loads(action.arguments),
        result=action.result,
        created_at=action.created_at,
    )


def _own_session(db, project, user, session_id: int) -> ChatSession:
    session = db.get(ChatSession, session_id)
    if session is None or session.user_id != user.id or session.project_id != project.id:
        raise HTTPException(404, "Session not found")
    return session


def _own_action(db, project, user, action_id: int) -> AgentAction:
    action = db.get(AgentAction, action_id)
    if action is None or action.user_id != user.id or action.project_id != project.id:
        raise HTTPException(404, "Action not found")
    return action


@router.post("/chat", response_model=ChatResponse)
@limiter.limit("20/minute")
def chat(request: Request, project_id: int, body: ChatRequest, db: DbSession, user: CurrentUser):
    project = get_accessible_project(db, user, project_id)
    if body.provider == "external" and not external_available(db.get(Workspace, project.workspace_id)):
        raise HTTPException(403, "External AI is not enabled for this workspace")

    created = not body.session_id
    if created:
        session = ChatSession(
            workspace_id=project.workspace_id,
            project_id=project.id,
            user_id=user.id,
            title=body.message[:60],
        )
        db.add(session)
        db.flush()
    else:
        session = _own_session(db, project, user, body.session_id)

    try:
        result = run_agent(db, project, user, session, body.message, body.provider)
    except (ExternalAIDisabled, AllProvidersFailed) as exc:
        db.rollback()
        if created:
            db.delete(db.get(ChatSession, session.id))
            db.commit()
        if isinstance(exc, ExternalAIDisabled):
            raise HTTPException(403, "External AI is not enabled for this workspace") from None
        detail = "; ".join(exc.attempts)
        raise HTTPException(503, f"The AI model is unavailable ({detail}). Is Ollama running?") from exc

    return ChatResponse(
        session_id=session.id,
        answer=result.answer,
        steps=[StepOut(tool=s.tool, arguments=s.arguments, summary=s.summary) for s in result.steps],
        pending_actions=[_action_out(a) for a in result.pending],
        provider=result.provider,
        model=result.model,
        latency_ms=result.latency_ms,
        fallback_used=result.fallback_used,
    )


@router.get("/sessions", response_model=list[SessionOut])
def list_sessions(project_id: int, db: DbSession, user: CurrentUser):
    project = get_accessible_project(db, user, project_id)
    query = (
        select(ChatSession)
        .where(ChatSession.project_id == project.id, ChatSession.user_id == user.id)
        .order_by(ChatSession.id.desc())
        .limit(50)
    )
    return db.scalars(query).all()


@router.get("/sessions/{session_id}/messages", response_model=list[MessageOut])
def session_messages(project_id: int, session_id: int, db: DbSession, user: CurrentUser):
    project = get_accessible_project(db, user, project_id)
    session = _own_session(db, project, user, session_id)
    query = select(ChatMessage).where(ChatMessage.session_id == session.id).order_by(ChatMessage.id)
    return db.scalars(query).all()


@router.post("/sessions/clear")
def clear_sessions(project_id: int, body: ClearRequest, db: DbSession, user: CurrentUser):
    """Delete some or all of the caller's own chats in this project, with their messages and actions."""
    project = get_accessible_project(db, user, project_id)
    if body.clear_all == (body.ids is not None):
        raise HTTPException(422, "Send either ids or clear_all")
    query = select(ChatSession.id).where(ChatSession.project_id == project.id, ChatSession.user_id == user.id)
    if body.ids is not None:
        query = query.where(ChatSession.id.in_(body.ids))
    ids = list(db.scalars(query).all())
    if ids:
        db.execute(delete(AgentAction).where(AgentAction.session_id.in_(ids)))
        db.execute(delete(ChatMessage).where(ChatMessage.session_id.in_(ids)))
        db.execute(delete(ChatSession).where(ChatSession.id.in_(ids)))
        db.commit()
    return {"deleted": len(ids)}


@router.get("/actions", response_model=list[ActionOut])
def list_pending_actions(project_id: int, db: DbSession, user: CurrentUser):
    project = get_accessible_project(db, user, project_id)
    query = (
        select(AgentAction)
        .where(
            AgentAction.project_id == project.id,
            AgentAction.user_id == user.id,
            AgentAction.status == "pending",
        )
        .order_by(AgentAction.id)
    )
    return [_action_out(a) for a in db.scalars(query).all()]


@router.post("/actions/{action_id}/confirm", response_model=ActionOut)
def confirm_action(project_id: int, action_id: int, db: DbSession, user: CurrentUser):
    project = get_accessible_project(db, user, project_id)
    action = _own_action(db, project, user, action_id)
    if action.status != "pending":
        raise HTTPException(409, "This action was already handled")
    try:
        action.result = apply(ToolContext(db=db, user=user, project=project), action.tool, json.loads(action.arguments))[:500]
        action.status = "executed"
    except ToolError as exc:
        db.rollback()
        action = _own_action(db, project, user, action_id)
        action.status = "failed"
        action.result = str(exc)[:500]
    action.resolved_at = utcnow()
    db.commit()
    return _action_out(action)


@router.post("/actions/{action_id}/reject", response_model=ActionOut)
def reject_action(project_id: int, action_id: int, db: DbSession, user: CurrentUser):
    project = get_accessible_project(db, user, project_id)
    action = _own_action(db, project, user, action_id)
    if action.status != "pending":
        raise HTTPException(409, "This action was already handled")
    action.status = "rejected"
    action.resolved_at = utcnow()
    db.commit()
    return _action_out(action)
