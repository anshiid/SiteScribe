from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, update

from app.api.deps import DbSession, require_roles
from app.core.timeutil import utcnow
from app.db.models import RefreshToken, Role, User
from app.schemas.user import UserAdminOut, UserStatusUpdate

router = APIRouter(prefix="/users", tags=["users"])

ManagerOrAdmin = Depends(require_roles(Role.ADMIN, Role.MANAGER))
AdminOnly = Depends(require_roles(Role.ADMIN))


@router.get("", response_model=list[UserAdminOut])
def list_users(db: DbSession, user: User = ManagerOrAdmin):
    query = select(User).where(User.workspace_id == user.workspace_id)
    if user.role == Role.MANAGER.value:
        query = query.where(User.role == Role.MEMBER.value, User.is_active.is_(True))
    return db.scalars(query.order_by(User.full_name)).all()


@router.patch("/{user_id}", response_model=UserAdminOut)
def set_user_status(
    user_id: int,
    body: UserStatusUpdate,
    db: DbSession,
    admin: User = AdminOnly,
):
    target = db.get(User, user_id)
    if target is None or target.workspace_id != admin.workspace_id:
        raise HTTPException(404, "User not found")
    if target.id == admin.id:
        raise HTTPException(400, "You cannot change your own status")
    target.is_active = body.is_active
    if not body.is_active:
        db.execute(
            update(RefreshToken)
            .where(RefreshToken.user_id == target.id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=utcnow())
        )
    db.commit()
    return target
