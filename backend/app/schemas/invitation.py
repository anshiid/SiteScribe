from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, EmailStr, Field, StringConstraints

InviteRole = Literal["admin", "manager", "member"]
FullName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]


class InvitationCreate(BaseModel):
    email: EmailStr
    role: InviteRole = "member"
    project_id: int | None = None


class InvitationOut(BaseModel):
    id: int
    email: EmailStr
    role: str
    project_id: int | None
    expires_at: datetime
    accepted_at: datetime | None

    model_config = {"from_attributes": True}


class InvitationCreated(InvitationOut):
    invite_link: str


class AcceptInvitation(BaseModel):
    token: str = Field(min_length=20, max_length=200)
    full_name: FullName
    password: str = Field(min_length=12, max_length=128)
