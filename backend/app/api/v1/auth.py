from typing import Literal

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select

from app.api.deps import CurrentUser, DbSession
from app.core.security import create_access_token, verify_password
from app.db.models import User
from app.schemas.auth import LoginRequest, TokenResponse, UserOut

router = APIRouter(prefix="/auth", tags=["auth"])

Portal = Literal["admin", "manager", "member"]


@router.post("/login/{portal}", response_model=TokenResponse)
def login(portal: Portal, body: LoginRequest, db: DbSession):
    user = db.scalar(select(User).where(User.email == body.email.lower()))
    password_ok = verify_password(body.password, user.password_hash if user else None)
    if not (user and password_ok and user.is_active and user.role == portal):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid email or password")
    return TokenResponse(
        access_token=create_access_token(user.id, user.role, user.workspace_id)
    )


@router.get("/me", response_model=UserOut)
def me(user: CurrentUser):
    return user
