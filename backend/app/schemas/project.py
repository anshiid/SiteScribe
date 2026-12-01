from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints

ProjectName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]
ProjectStatus = Literal["active", "on_hold", "completed", "archived"]


class ProjectCreate(BaseModel):
    name: ProjectName
    description: str | None = Field(default=None, max_length=5000)


class ProjectUpdate(BaseModel):
    name: ProjectName | None = None
    description: str | None = Field(default=None, max_length=5000)
    status: ProjectStatus | None = None


class ProjectOut(BaseModel):
    id: int
    name: str
    description: str | None
    status: str
    created_by: int
    created_at: datetime

    model_config = {"from_attributes": True}


class MemberAdd(BaseModel):
    user_id: int
