from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select

from app.api.deps import CurrentUser, DbSession, require_roles
from app.db.models import Project, ProjectMember, Role, User
from app.schemas.auth import UserOut
from app.schemas.project import MemberAdd, ProjectCreate, ProjectOut, ProjectUpdate
from app.services.access import get_accessible_project, is_project_member

router = APIRouter(prefix="/projects", tags=["projects"])

Manager = Depends(require_roles(Role.ADMIN, Role.MANAGER))


@router.post("", response_model=ProjectOut, status_code=201)
def create_project(body: ProjectCreate, db: DbSession, user: User = Manager):
    project = Project(
        workspace_id=user.workspace_id,
        name=body.name,
        description=body.description,
        created_by=user.id,
    )
    db.add(project)
    db.flush()
    if user.role == Role.MANAGER.value:
        db.add(ProjectMember(project_id=project.id, user_id=user.id))
    db.commit()
    return project


@router.get("", response_model=list[ProjectOut])
def list_projects(db: DbSession, user: CurrentUser, include_archived: bool = False):
    query = select(Project).where(Project.workspace_id == user.workspace_id)
    if user.role != Role.ADMIN.value:
        query = query.join(ProjectMember, ProjectMember.project_id == Project.id).where(
            ProjectMember.user_id == user.id
        )
    if not include_archived:
        query = query.where(Project.status != "archived")
    query = query.order_by(Project.created_at.desc(), Project.id.desc())
    return db.scalars(query).all()


@router.get("/{project_id}", response_model=ProjectOut)
def get_project(project_id: int, db: DbSession, user: CurrentUser):
    return get_accessible_project(db, user, project_id)


@router.patch("/{project_id}", response_model=ProjectOut)
def update_project(project_id: int, body: ProjectUpdate, db: DbSession, user: User = Manager):
    project = get_accessible_project(db, user, project_id)
    data = body.model_dump(exclude_unset=True)
    for field in ("name", "status"):
        if field in data and data[field] is None:
            raise HTTPException(422, f"{field} cannot be null")
    for field, value in data.items():
        setattr(project, field, value)
    db.commit()
    return project


@router.get("/{project_id}/members", response_model=list[UserOut])
def list_members(project_id: int, db: DbSession, user: CurrentUser):
    project = get_accessible_project(db, user, project_id)
    query = (
        select(User)
        .join(ProjectMember, ProjectMember.user_id == User.id)
        .where(ProjectMember.project_id == project.id)
        .order_by(User.full_name)
    )
    return db.scalars(query).all()


@router.post("/{project_id}/members", response_model=UserOut, status_code=201)
def add_member(project_id: int, body: MemberAdd, db: DbSession, user: User = Manager):
    project = get_accessible_project(db, user, project_id)
    target = db.get(User, body.user_id)
    if target is None or target.workspace_id != user.workspace_id or not target.is_active:
        raise HTTPException(404, "User not found")
    if is_project_member(db, project.id, target.id):
        raise HTTPException(409, "User is already a member of this project")
    db.add(ProjectMember(project_id=project.id, user_id=target.id))
    db.commit()
    return target


@router.delete("/{project_id}/members/{user_id}", status_code=204)
def remove_member(project_id: int, user_id: int, db: DbSession, user: User = Manager):
    project = get_accessible_project(db, user, project_id)
    row = db.scalar(
        select(ProjectMember).where(
            ProjectMember.project_id == project.id, ProjectMember.user_id == user_id
        )
    )
    if row is None:
        raise HTTPException(404, "Member not found")
    db.delete(row)
    db.commit()
