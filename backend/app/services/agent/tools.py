import re
from dataclasses import dataclass
from datetime import date

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.db.models import Project, ProjectMember, Risk, Role, Task, User
from app.services.access import is_project_member
from app.services.analysis.health import analyze
from app.services.extraction.owners import match_owner
from app.services.qa.answering import citation_label
from app.services.retrieval.embeddings import EmbeddingUnavailable
from app.services.retrieval.search import hybrid_search

READ_TOOLS = ("search_documents", "list_tasks", "list_risks", "get_project_health")
WRITE_TOOLS = ("create_task", "update_task")
STATUSES = {"open", "in_progress", "done", "blocked"}
PRIORITIES = {"low", "medium", "high"}
SEVERITIES = {"low", "medium", "high"}
RISK_STATUSES = {"open", "mitigating", "resolved", "accepted"}
MAX_RESULT_CHARS = 1500


class ToolError(Exception):
    """A problem the model can read and correct."""


@dataclass
class ToolContext:
    db: Session
    user: User
    project: Project


def clip(text: str, limit: int = MAX_RESULT_CHARS) -> str:
    return text if len(text) <= limit else text[: limit - 3] + "..."


def sanitize(text: str) -> str:
    """Stop tool output from closing or opening the tool_result tag."""
    return re.sub(r"(?i)</?\s*tool_result", "[tool_result", text)


def _is_manager(user: User) -> bool:
    return user.role in (Role.ADMIN.value, Role.MANAGER.value)


def _int(value, low: int, high: int, default):
    try:
        number = int(value)
    except (TypeError, ValueError):
        return default
    return max(low, min(high, number))


def _date(value, field: str) -> date | None:
    if value in (None, ""):
        return None
    try:
        return date.fromisoformat(str(value))
    except ValueError:
        raise ToolError(f"{field} must be a date like 2026-12-31") from None


def _choice(value, allowed: set[str], field: str) -> str | None:
    if value in (None, ""):
        return None
    text = str(value).strip().lower()
    if text not in allowed:
        raise ToolError(f"{field} must be one of: {', '.join(sorted(allowed))}")
    return text


def _find_member(ctx: ToolContext, name: str) -> User:
    members = list(
        ctx.db.scalars(
            select(User)
            .join(ProjectMember, ProjectMember.user_id == User.id)
            .where(ProjectMember.project_id == ctx.project.id, User.is_active.is_(True))
        )
    )
    member = match_owner(name, members)
    if member is None:
        raise ToolError(f"'{name}' does not match exactly one project member.")
    return member


def _search_documents(ctx: ToolContext, args: dict) -> str:
    query = str(args.get("query") or "").strip()
    if len(query) < 2:
        raise ToolError("query is required")
    try:
        hits = hybrid_search(ctx.db, ctx.project, query, _int(args.get("top_k"), 1, 6, 4))
    except EmbeddingUnavailable:
        raise ToolError("Document search is unavailable right now.") from None
    if not hits:
        return "No matching passages found."
    lines = []
    for hit in hits:
        label = citation_label(hit)
        lines.append(f"[{label}] {hit.chunk.text[:350]}")
    return "\n".join(lines)


STOPWORDS = {
    "will", "what", "when", "which", "does", "that", "this", "with", "from", "have", "been",
    "task", "tasks", "assigned", "responsible", "owner", "deadline", "about",
}


def _keywords(text: str) -> list[str]:
    words = re.findall(r"[^\W_]+", text.lower())
    return [word[:6] for word in words if len(word) >= 4 and word not in STOPWORDS]


def _list_tasks(ctx: ToolContext, args: dict) -> str:
    confirmed = (Task.project_id == ctx.project.id, Task.review_state == "confirmed")
    if not _is_manager(ctx.user):  # team members see only the tasks assigned to them
        confirmed = (*confirmed, Task.owner_user_id == ctx.user.id)
    stmt = select(Task).where(*confirmed)
    raw_status = str(args.get("status") or "").strip().lower()
    overdue_only = args.get("overdue") in (True, "true") or raw_status == "overdue"
    status = _choice(None if raw_status == "overdue" else raw_status, STATUSES, "status")
    words = _keywords(str(args.get("query") or ""))
    owner = str(args.get("owner") or "").strip().lower()
    if owner and not ctx.db.scalar(
        select(func.count(Task.id)).where(*confirmed, func.lower(Task.owner_name).contains(owner))
    ):
        # The model put a task description in the owner field: treat it as key words.
        words += _keywords(owner)
        owner = ""
    if status:
        stmt = stmt.where(Task.status == status)
    if owner:
        stmt = stmt.where(func.lower(Task.owner_name).contains(owner))
    if overdue_only:
        stmt = stmt.where(Task.due_date < date.today(), Task.status != "done")
    due_before = _date(args.get("due_before"), "due_before")
    if due_before:
        stmt = stmt.where(Task.due_date <= due_before)
    stmt = stmt.order_by(case((Task.due_date.is_(None), 1), else_=0), Task.due_date, Task.id).limit(200)
    tasks = list(ctx.db.scalars(stmt).all())
    if words:

        def score(task: Task) -> int:
            text = f"{task.title} {task.description or ''}".lower()
            return sum(1 for word in words if word in text)

        tasks = sorted((t for t in tasks if score(t) > 0), key=lambda t: -score(t))
    tasks = tasks[:20]
    label = "overdue tasks" if overdue_only else "tasks"
    if not tasks:
        filtered = bool(status or owner or words or overdue_only or due_before)
        hint = " Try list_tasks without filters, or search_documents." if filtered else ""
        return f"No {label} found.{hint}"
    lines = [f"Found {len(tasks)} {label} (today is {date.today()}):"]
    lines += [
        f"#{t.id} {t.title} | owner: {t.owner_name or 'none'} | due: {t.due_date or 'none'} | "
        f"{t.status} | priority: {t.priority or 'none'}"
        for t in tasks
    ]
    return "\n".join(lines)


def _list_risks(ctx: ToolContext, args: dict) -> str:
    query = select(Risk).where(Risk.project_id == ctx.project.id, Risk.review_state == "confirmed")
    severity = _choice(args.get("severity"), SEVERITIES, "severity")
    if severity:
        query = query.where(Risk.severity == severity)
    status = _choice(args.get("status"), RISK_STATUSES, "status")
    if status:
        query = query.where(Risk.status == status)
    rank = case((Risk.severity == "high", 0), (Risk.severity == "medium", 1), else_=2)
    risks = ctx.db.scalars(query.order_by(rank, Risk.id).limit(15)).all()
    if not risks:
        return "No matching risks."
    return "\n".join(f"#{r.id} [{r.severity}/{r.category}/{r.status}] {r.title}" for r in risks)


def _get_project_health(ctx: ToolContext, args: dict) -> str:
    from app.api.v1.health import _load

    as_of = _date(args.get("as_of"), "as_of") or date.today()
    _, infos, links, risks = _load(ctx.db, ctx.project, ctx.user)
    result = analyze(infos, [(link.task_id, link.depends_on_task_id) for link in links], risks, as_of)
    if result.status == "no_data":
        return "There is no confirmed project data yet."
    lines = [
        f"Health on {as_of}: {result.status}, score {result.score}/100.",
        f"Tasks: {result.task_counts}",
        f"Active risks: {result.risk_counts}",
    ]
    lines += [f"- ({s.severity}) {s.message}" for s in result.signals[:6]]
    return "\n".join(lines)


_READERS = {
    "search_documents": _search_documents,
    "list_tasks": _list_tasks,
    "list_risks": _list_risks,
    "get_project_health": _get_project_health,
}


def run_read_tool(ctx: ToolContext, tool: str, args: dict) -> str:
    return _READERS[tool](ctx, args)


def _check_update_permission(user: User, task: Task, changes: dict) -> None:
    if _is_manager(user):
        return
    if set(changes) - {"status"}:
        raise ToolError("Team members can only change the status of tasks.")
    if task.owner_user_id != user.id or task.review_state != "confirmed":
        raise ToolError("Team members can only update their own tasks.")


def _propose_create(ctx: ToolContext, args: dict) -> tuple[dict, str]:
    if not _is_manager(ctx.user):
        raise ToolError("Only managers and admins can create tasks.")
    title = str(args.get("title") or "").strip()[:300]
    if not title:
        raise ToolError("title is required")
    normalized: dict = {"title": title}
    parts = []
    owner_text = str(args.get("owner") or "").strip()
    if owner_text:
        owner = _find_member(ctx, owner_text)
        normalized["owner_user_id"] = owner.id
        parts.append(f"owner {owner.full_name}")
    due = _date(args.get("due_date"), "due_date")
    if due:
        normalized["due_date"] = due.isoformat()
        parts.append(f"due {due.isoformat()}")
    priority = _choice(args.get("priority"), PRIORITIES, "priority")
    if priority:
        normalized["priority"] = priority
        parts.append(f"priority {priority}")
    suffix = f" ({', '.join(parts)})" if parts else ""
    return normalized, f"Create task '{title}'{suffix}"


def _propose_update(ctx: ToolContext, args: dict) -> tuple[dict, str]:
    task_id = _int(args.get("task_id"), 1, 10**9, None)
    if task_id is None:
        raise ToolError("task_id is required")
    task = ctx.db.get(Task, task_id)
    if task is None or task.project_id != ctx.project.id:
        raise ToolError(f"Task #{task_id} was not found in this project.")
    changes: dict = {}
    labels = []
    status = _choice(args.get("status"), STATUSES, "status")
    if status:
        changes["status"] = status
        labels.append(f"status to {status}")
    due = _date(args.get("due_date"), "due_date")
    if due:
        changes["due_date"] = due.isoformat()
        labels.append(f"due date to {due.isoformat()}")
    priority = _choice(args.get("priority"), PRIORITIES, "priority")
    if priority:
        changes["priority"] = priority
        labels.append(f"priority to {priority}")
    owner_text = str(args.get("owner") or "").strip()
    if owner_text:
        owner = _find_member(ctx, owner_text)
        changes["owner_user_id"] = owner.id
        labels.append(f"owner to {owner.full_name}")
    if not changes:
        raise ToolError("Nothing to change: give status, due_date, priority or owner.")
    _check_update_permission(ctx.user, task, changes)
    return {"task_id": task.id, "changes": changes}, f"Update task #{task.id} '{task.title}': {', '.join(labels)}"


def propose(ctx: ToolContext, tool: str, args: dict) -> tuple[dict, str]:
    """Validate a write request. Nothing is changed until the user confirms."""
    return _propose_create(ctx, args) if tool == "create_task" else _propose_update(ctx, args)


def _owner_for_apply(ctx: ToolContext, owner_id: int) -> User:
    owner = ctx.db.get(User, owner_id)
    if owner is None or not is_project_member(ctx.db, ctx.project.id, owner.id):
        raise ToolError("The owner is no longer a project member.")
    return owner


def apply(ctx: ToolContext, tool: str, normalized: dict) -> str:
    """Carry out a confirmed write. Permissions are checked again."""
    if tool == "create_task":
        if not _is_manager(ctx.user):
            raise ToolError("Only managers and admins can create tasks.")
        owner = _owner_for_apply(ctx, normalized["owner_user_id"]) if "owner_user_id" in normalized else None
        task = Task(
            workspace_id=ctx.project.workspace_id,
            project_id=ctx.project.id,
            title=normalized["title"],
            owner_user_id=owner.id if owner else None,
            owner_name=owner.full_name if owner else None,
            due_date=date.fromisoformat(normalized["due_date"]) if "due_date" in normalized else None,
            priority=normalized.get("priority"),
            status="open",
            review_state="confirmed",
            source="manual",
            created_by=ctx.user.id,
        )
        ctx.db.add(task)
        ctx.db.commit()
        return f"Created task #{task.id} '{task.title}'."

    task = ctx.db.get(Task, normalized["task_id"])
    if task is None or task.project_id != ctx.project.id:
        raise ToolError("The task no longer exists.")
    changes = normalized["changes"]
    _check_update_permission(ctx.user, task, changes)
    if "status" in changes:
        task.status = changes["status"]
    if "due_date" in changes:
        task.due_date = date.fromisoformat(changes["due_date"])
    if "priority" in changes:
        task.priority = changes["priority"]
    if "owner_user_id" in changes:
        owner = _owner_for_apply(ctx, changes["owner_user_id"])
        task.owner_user_id = owner.id
        task.owner_name = owner.full_name
    ctx.db.commit()
    return f"Updated task #{task.id} '{task.title}'."
