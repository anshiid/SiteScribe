from fastapi import APIRouter, Depends

from app.api.deps import require_roles
from app.db.models import Role, User

router = APIRouter(prefix="/admin", tags=["admin"])


@router.get("/ping")
def ping(user: User = Depends(require_roles(Role.ADMIN))):
    return {"message": "admin access granted", "user": user.email}
