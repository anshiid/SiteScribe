from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Project, ProjectMember, Role, User


def is_project_member(db: Session, project_id: int, user_id: int) -> bool:
    found = db.scalar(
        select(ProjectMember.id).where(
            ProjectMember.project_id == project_id,
            ProjectMember.user_id == user_id,
        )
    )
    return found is not None


def get_accessible_project(db: Session, user: User, project_id: int) -> Project:
    """Return the project, or 404 if it is missing, in another workspace, or not the user's."""
    project = db.get(Project, project_id)
    if project is None or project.workspace_id != user.workspace_id:
        raise HTTPException(404, "Project not found")
    if user.role != Role.ADMIN.value and not is_project_member(db, project.id, user.id):
        raise HTTPException(404, "Project not found")
    return project
