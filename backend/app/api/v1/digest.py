from datetime import date

from fastapi import APIRouter
from sqlalchemy import select

from app.api.deps import CurrentUser, DbSession
from app.api.v1.health import _load
from app.db.models import Project, ProjectMember, Role, User
from app.schemas.digest import DigestOut, DigestProject, DigestTask
from app.services.analysis.health import analyze

router = APIRouter(tags=["digest"])


def _render(today: date, entries: list[DigestProject]) -> str:
    if not entries:
        return "No projects to report."
    lines = [f"SiteScribe digest for {today}"]
    for p in entries:
        score = "no data" if p.score is None else f"{p.score}/100"
        lines += ["", f"{p.name}: {p.status} ({score})"]
        if p.overdue:
            lines.append(f"Overdue ({p.overdue_count}):")
            lines += [f"- {t.title} ({t.owner or 'unassigned'}, {t.days_overdue} days)" for t in p.overdue]
        if p.upcoming:
            lines.append("Due in the next 7 days:")
            lines += [f"- {t.title} ({t.owner or 'unassigned'}, {t.due_date})" for t in p.upcoming]
        if p.high_risks:
            lines.append("High risks:")
            lines += [f"- {r}" for r in p.high_risks]
    return "\n".join(lines)


@router.get("/digest", response_model=DigestOut)
def digest(db: DbSession, user: CurrentUser, as_of: date | None = None):
    today = as_of or date.today()
    show_emails = user.role in (Role.ADMIN.value, Role.MANAGER.value)
    query = select(Project).where(Project.workspace_id == user.workspace_id, Project.status != "archived")
    if user.role != Role.ADMIN.value:
        query = query.join(ProjectMember, ProjectMember.project_id == Project.id).where(
            ProjectMember.user_id == user.id
        )

    entries: list[DigestProject] = []
    for project in db.scalars(query.order_by(Project.id)).all():
        tasks, infos, links, risks = _load(db, project, user)
        result = analyze(infos, [(link.task_id, link.depends_on_task_id) for link in links], risks, today)
        owner_ids = {task.id: task.owner_user_id for task in tasks}
        emails: dict[int, str] = {}
        if show_emails:
            wanted = {owner_ids[info.id] for info, _ in result.overdue if owner_ids.get(info.id)}
            if wanted:
                emails = {u.id: u.email for u in db.scalars(select(User).where(User.id.in_(wanted)))}

        def brief(info, days=None, emails=emails, owner_ids=owner_ids):
            return DigestTask(
                id=info.id,
                title=info.title,
                owner=info.owner,
                owner_email=emails.get(owner_ids.get(info.id)),
                due_date=info.due_date,
                days_overdue=days,
            )

        entries.append(
            DigestProject(
                id=project.id,
                name=project.name,
                status=result.status,
                score=result.score,
                overdue_count=result.task_counts["overdue"],
                overdue=[brief(info, days) for info, days in result.overdue],
                upcoming=[brief(info) for info in result.upcoming if (info.due_date - today).days <= 7],
                high_risks=[r.title for r in risks if r.severity == "high" and r.status in ("open", "mitigating")][:5],
                top_signals=[s.message for s in result.signals[:5]],
            )
        )
    return DigestOut(
        as_of=today,
        overdue_total=sum(p.overdue_count for p in entries),
        projects=entries,
        text=_render(today, entries),
    )
