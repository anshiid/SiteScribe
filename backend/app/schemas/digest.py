from datetime import date

from pydantic import BaseModel


class DigestTask(BaseModel):
    id: int
    title: str
    owner: str | None
    owner_email: str | None = None
    due_date: date | None
    days_overdue: int | None = None


class DigestProject(BaseModel):
    id: int
    name: str
    status: str
    score: int | None
    overdue_count: int
    overdue: list[DigestTask]
    upcoming: list[DigestTask]
    high_risks: list[str]
    top_signals: list[str]


class DigestOut(BaseModel):
    as_of: date
    overdue_total: int
    projects: list[DigestProject]
    text: str
