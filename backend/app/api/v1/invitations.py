from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError

from app.api.deps import DbSession, require_roles
from app.core.config import settings
from app.core.rate_limit import limiter
from app.core.security import hash_password
from app.core.timeutil import as_utc, utcnow
from app.core.tokens import generate_token, hash_token
from app.db.models import Invitation, Project, ProjectMember, Role, User
from app.schemas.auth import UserOut
from app.schemas.invitation import (
    AcceptInvitation,
    InvitationCreate,
    InvitationCreated,
    InvitationOut,
)

router = APIRouter(prefix="/invitations", tags=["invitations"])

Inviter = Depends(require_roles(Role.ADMIN, Role.MANAGER))


@router.post("", response_model=InvitationCreated, status_code=201)
def create_invitation(body: InvitationCreate, db: DbSession, inviter: User = Inviter):
    if inviter.role == Role.MANAGER.value and body.role != Role.MEMBER.value:
        raise HTTPException(403, "Managers can only invite team members")

    email = body.email.lower()
    if db.scalar(select(User.id).where(User.email == email)):
        raise HTTPException(409, "A user with this email already exists")

    if body.project_id is not None:
        project = db.get(Project, body.project_id)
        if project is None or project.workspace_id != inviter.workspace_id:
            raise HTTPException(404, "Project not found")
        if inviter.role == Role.MANAGER.value:
            is_member = db.scalar(
                select(ProjectMember.id).where(
                    ProjectMember.project_id == project.id,
                    ProjectMember.user_id == inviter.id,
                )
            )
            if not is_member and project.created_by != inviter.id:
                raise HTTPException(403, "You can only invite people to your own projects")

    # A new invite replaces any pending one for the same email.
    db.execute(
        delete(Invitation).where(
            Invitation.workspace_id == inviter.workspace_id,
            Invitation.email == email,
            Invitation.accepted_at.is_(None),
        )
    )
    token = generate_token()
    invitation = Invitation(
        workspace_id=inviter.workspace_id,
        email=email,
        role=body.role,
        token_hash=hash_token(token),
        invited_by=inviter.id,
        project_id=body.project_id,
        expires_at=utcnow() + timedelta(hours=settings.invitation_hours),
    )
    db.add(invitation)
    db.commit()
    db.refresh(invitation)
    link = f"{settings.frontend_url}/accept-invite?token={token}"
    return InvitationCreated(
        **InvitationOut.model_validate(invitation).model_dump(), invite_link=link
    )


@router.get("", response_model=list[InvitationOut])
def list_invitations(db: DbSession, inviter: User = Inviter):
    query = select(Invitation).where(
        Invitation.workspace_id == inviter.workspace_id,
        Invitation.accepted_at.is_(None),
    )
    if inviter.role == Role.MANAGER.value:
        query = query.where(Invitation.invited_by == inviter.id)
    return db.scalars(query.order_by(Invitation.created_at.desc())).all()


@router.delete("/{invitation_id}", status_code=204)
def revoke_invitation(invitation_id: int, db: DbSession, inviter: User = Inviter):
    invitation = db.get(Invitation, invitation_id)
    if (
        invitation is None
        or invitation.workspace_id != inviter.workspace_id
        or invitation.accepted_at is not None
        or (inviter.role == Role.MANAGER.value and invitation.invited_by != inviter.id)
    ):
        raise HTTPException(404, "Invitation not found")
    db.delete(invitation)
    db.commit()


@router.post("/accept", response_model=UserOut, status_code=201)
@limiter.limit("10/minute")
def accept_invitation(request: Request, body: AcceptInvitation, db: DbSession):
    invitation = db.scalar(
        select(Invitation).where(Invitation.token_hash == hash_token(body.token))
    )
    if (
        invitation is None
        or invitation.accepted_at is not None
        or as_utc(invitation.expires_at) <= utcnow()
    ):
        raise HTTPException(400, "Invalid or expired invitation")
    if db.scalar(select(User.id).where(User.email == invitation.email)):
        raise HTTPException(409, "An account with this email already exists")

    user = User(
        workspace_id=invitation.workspace_id,
        email=invitation.email,
        full_name=body.full_name,
        password_hash=hash_password(body.password),
        role=invitation.role,
    )
    db.add(user)
    db.flush()
    if invitation.project_id is not None:
        db.add(ProjectMember(project_id=invitation.project_id, user_id=user.id))
    invitation.accepted_at = utcnow()
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "An account with this email already exists") from None
    return user
