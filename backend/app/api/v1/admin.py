from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import case, func, select

from app.api.deps import DbSession, require_roles
from app.core.config import settings
from app.core.timeutil import utcnow
from app.db.models import LLMUsageLog, Role, User, Workspace
from app.schemas.admin import UsageRow, WorkspaceOut, WorkspaceUpdate

router = APIRouter(prefix="/admin", tags=["admin"])

AdminOnly = Depends(require_roles(Role.ADMIN))


def _workspace_out(workspace: Workspace) -> WorkspaceOut:
    return WorkspaceOut(
        id=workspace.id,
        name=workspace.name,
        allow_external_llm=workspace.allow_external_llm,
        external_llm_configured=bool(settings.ifm_api_key),
        llm_mode=settings.llm_provider,
    )


@router.get("/ping")
def ping(user: User = AdminOnly):
    return {"message": "admin access granted", "user": user.email}


@router.get("/workspace", response_model=WorkspaceOut)
def get_workspace(db: DbSession, admin: User = AdminOnly):
    return _workspace_out(db.get(Workspace, admin.workspace_id))


@router.patch("/workspace", response_model=WorkspaceOut)
def update_workspace(body: WorkspaceUpdate, db: DbSession, admin: User = AdminOnly):
    workspace = db.get(Workspace, admin.workspace_id)
    if body.allow_external_llm and not settings.ifm_api_key:
        raise HTTPException(400, "No IFM API key is configured on the server")
    workspace.allow_external_llm = body.allow_external_llm
    db.commit()
    return _workspace_out(workspace)


@router.get("/llm-usage", response_model=list[UsageRow])
def llm_usage(db: DbSession, admin: User = AdminOnly, days: int = Query(7, ge=1, le=90)):
    since = utcnow() - timedelta(days=days)
    rows = db.execute(
        select(
            LLMUsageLog.provider,
            LLMUsageLog.model,
            func.count(LLMUsageLog.id).label("calls"),
            func.sum(case((LLMUsageLog.success.is_(True), 1), else_=0)).label("successes"),
            func.avg(case((LLMUsageLog.success.is_(True), LLMUsageLog.latency_ms))).label("avg_latency_ms"),
            func.sum(LLMUsageLog.prompt_tokens).label("prompt_tokens"),
            func.sum(LLMUsageLog.completion_tokens).label("completion_tokens"),
        )
        .where(LLMUsageLog.workspace_id == admin.workspace_id, LLMUsageLog.created_at >= since)
        .group_by(LLMUsageLog.provider, LLMUsageLog.model)
    ).all()
    return [
        UsageRow(
            provider=row.provider,
            model=row.model,
            calls=row.calls,
            successes=row.successes or 0,
            avg_latency_ms=round(row.avg_latency_ms, 1) if row.avg_latency_ms is not None else None,
            prompt_tokens=row.prompt_tokens or 0,
            completion_tokens=row.completion_tokens or 0,
        )
        for row in rows
    ]
