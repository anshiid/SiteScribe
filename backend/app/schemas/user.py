from pydantic import BaseModel

from app.schemas.auth import UserOut


class UserAdminOut(UserOut):
    is_active: bool


class UserStatusUpdate(BaseModel):
    is_active: bool
