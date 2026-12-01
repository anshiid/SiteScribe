import uuid
from datetime import datetime, timedelta
from typing import Literal

from fastapi import APIRouter, HTTPException, Request, Response, status
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, DbSession
from app.core.config import settings
from app.core.rate_limit import limiter
from app.core.security import create_access_token, verify_password
from app.core.timeutil import as_utc, utcnow
from app.core.tokens import generate_token, hash_token
from app.db.models import RefreshToken, User
from app.schemas.auth import LoginRequest, TokenResponse, UserOut

router = APIRouter(prefix="/auth", tags=["auth"])

Portal = Literal["admin", "manager", "member"]

REFRESH_COOKIE = "refresh_token"
REFRESH_COOKIE_PATH = "/api/v1/auth"


def _set_refresh_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        REFRESH_COOKIE,
        token,
        max_age=settings.refresh_token_days * 86400,
        httponly=True,
        secure=settings.environment != "development",
        samesite="strict",
        path=REFRESH_COOKIE_PATH,
    )


def _issue_refresh_token(db: Session, user_id: int, family_id: str, response: Response) -> None:
    token = generate_token()
    db.add(
        RefreshToken(
            user_id=user_id,
            family_id=family_id,
            token_hash=hash_token(token),
            expires_at=utcnow() + timedelta(days=settings.refresh_token_days),
        )
    )
    _set_refresh_cookie(response, token)


def _revoke_family(db: Session, family_id: str, now: datetime) -> None:
    db.execute(
        update(RefreshToken)
        .where(RefreshToken.family_id == family_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=now)
    )


def _not_authenticated() -> HTTPException:
    return HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated")


@router.post("/login/{portal}", response_model=TokenResponse)
@limiter.limit("10/minute")
def login(request: Request, response: Response, portal: Portal, body: LoginRequest, db: DbSession):
    user = db.scalar(select(User).where(User.email == body.email.lower()))
    password_ok = verify_password(body.password, user.password_hash if user else None)
    if not (user and password_ok and user.is_active and user.role == portal):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid email or password")
    _issue_refresh_token(db, user.id, str(uuid.uuid4()), response)
    db.commit()
    return TokenResponse(
        access_token=create_access_token(user.id, user.role, user.workspace_id)
    )


@router.post("/refresh", response_model=TokenResponse)
@limiter.limit("30/minute")
def refresh(request: Request, response: Response, db: DbSession):
    raw = request.cookies.get(REFRESH_COOKIE)
    if not raw:
        raise _not_authenticated()
    record = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == hash_token(raw)))
    if record is None:
        raise _not_authenticated()
    now = utcnow()
    if record.revoked_at is not None:
        # An already-used token came back: assume theft and end the whole session.
        _revoke_family(db, record.family_id, now)
        db.commit()
        raise _not_authenticated()
    if as_utc(record.expires_at) <= now:
        raise _not_authenticated()
    user = db.get(User, record.user_id)
    if user is None or not user.is_active:
        raise _not_authenticated()
    record.revoked_at = now
    _issue_refresh_token(db, user.id, record.family_id, response)
    db.commit()
    return TokenResponse(
        access_token=create_access_token(user.id, user.role, user.workspace_id)
    )


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(request: Request, db: DbSession):
    raw = request.cookies.get(REFRESH_COOKIE)
    if raw:
        record = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == hash_token(raw)))
        if record is not None:
            _revoke_family(db, record.family_id, utcnow())
            db.commit()
    out = Response(status_code=status.HTTP_204_NO_CONTENT)
    out.delete_cookie(REFRESH_COOKIE, path=REFRESH_COOKIE_PATH)
    return out


@router.get("/me", response_model=UserOut)
def me(user: CurrentUser):
    return user
