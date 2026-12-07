from types import SimpleNamespace

import pytest

from tests.helpers import headers, token_for
from tests.test_tasks import add_person

AS_OF = "2026-12-10"


@pytest.fixture()
def setup(client, make_user, db_session):
    make_user("manager@example.com", "manager")
    token = token_for(client, "manager", "manager@example.com")
    project_id = client.post("/api/v1/projects", json={"name": "Tower"}, headers=headers(token)).json()["id"]
    ahmed = add_person(db_session, project_id, "ahmed@example.com", "Ahmed Khan")
    base = f"/api/v1/projects/{project_id}"
    client.post(f"{base}/tasks", json={"title": "Late job", "due_date": "2026-12-01", "owner_user_id": ahmed.id}, headers=headers(token))
    client.post(f"{base}/tasks", json={"title": "Soon job", "due_date": "2026-12-12"}, headers=headers(token))
    client.post(f"{base}/risks", json={"title": "Crane breakdown", "severity": "high"}, headers=headers(token))
    return SimpleNamespace(token=token, project_id=project_id)


def digest(client, token):
    return client.get("/api/v1/digest", params={"as_of": AS_OF}, headers=headers(token))


def test_managers_get_overdue_tasks_with_owner_emails(client, setup):
    body = digest(client, setup.token).json()
    assert body["overdue_total"] == 1
    project = body["projects"][0]
    assert project["overdue"][0]["owner_email"] == "ahmed@example.com"
    assert project["overdue"][0]["days_overdue"] == 9
    assert [t["title"] for t in project["upcoming"]] == ["Soon job"]
    assert project["high_risks"] == ["Crane breakdown"]
    assert "Tower" in body["text"]
    assert "Late job" in body["text"]


def test_members_do_not_see_emails(client, setup):
    member = token_for(client, "member", "ahmed@example.com")
    project = digest(client, member).json()["projects"][0]
    assert project["overdue"][0]["title"] == "Late job"
    assert project["overdue"][0]["owner_email"] is None


def test_digest_only_includes_the_callers_projects(client, setup, make_user):
    make_user("other@example.com", "manager")
    other = token_for(client, "manager", "other@example.com")
    client.post("/api/v1/projects", json={"name": "Bridge"}, headers=headers(other))
    assert [p["name"] for p in digest(client, setup.token).json()["projects"]] == ["Tower"]
    assert [p["name"] for p in digest(client, other).json()["projects"]] == ["Bridge"]


def test_archived_projects_are_left_out(client, setup):
    client.patch(f"/api/v1/projects/{setup.project_id}", json={"status": "archived"}, headers=headers(setup.token))
    body = digest(client, setup.token).json()
    assert body["projects"] == []
    assert body["text"] == "No projects to report."


def test_digest_requires_login(client):
    assert client.get("/api/v1/digest").status_code == 401
