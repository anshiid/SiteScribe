import json
from types import SimpleNamespace

import pytest

from app.llm import router as llm_router
from mcp_server import tools
from mcp_server.client import ApiError, SiteScribeAPI
from tests.fakes import FakeProvider
from tests.helpers import PASSWORD, headers, token_for
from tests.test_tasks import add_person, upload


@pytest.fixture()
def setup(client, make_user, db_session):
    make_user("manager@example.com", "manager")
    token = token_for(client, "manager", "manager@example.com")
    project_id = client.post("/api/v1/projects", json={"name": "Tower"}, headers=headers(token)).json()["id"]
    add_person(db_session, project_id, "ahmed@example.com", "Ahmed Khan")
    upload(client, token, project_id, "delays.txt", b"Steel delivery may be delayed by two weeks because of port congestion.")
    return SimpleNamespace(token=token, project_id=project_id)


def api_for(client, email, portal, password=PASSWORD):
    return SiteScribeAPI("http://testserver", email, password, portal, http=client)


def test_login_and_project_listing(client, setup):
    assert "Tower" in tools.list_projects(api_for(client, "manager@example.com", "manager"))


def test_wrong_credentials_fail_clearly(client, setup):
    api = api_for(client, "manager@example.com", "manager", password="wrong-password-123")
    with pytest.raises(ApiError, match="Login failed"):
        tools.list_projects(api)


def test_an_expired_token_is_renewed(client, setup):
    api = api_for(client, "manager@example.com", "manager")
    tools.list_projects(api)
    api._token = "expired"
    assert "Tower" in tools.list_projects(api)


def test_search_returns_cited_passages(client, setup):
    api = api_for(client, "ahmed@example.com", "member")
    result = tools.search_documents(api, setup.project_id, "steel delivery delayed")
    assert "[delays.txt]" in result
    assert "port congestion" in result


def test_tasks_risks_and_health_are_formatted(client, setup):
    base = f"/api/v1/projects/{setup.project_id}"
    members = client.get(f"{base}/members", headers=headers(setup.token)).json()
    ahmed = next(m["id"] for m in members if m["email"] == "ahmed@example.com")
    client.post(
        f"{base}/tasks",
        json={"title": "Late job", "due_date": "2020-01-01", "owner_user_id": ahmed},
        headers=headers(setup.token),
    )
    client.post(
        f"{base}/tasks",
        json={"title": "Unassigned foundation work", "due_date": "2020-01-01"},
        headers=headers(setup.token),
    )
    client.post(f"{base}/risks", json={"title": "Crane breakdown", "severity": "high"}, headers=headers(setup.token))
    api = api_for(client, "ahmed@example.com", "member")
    assert "Late job" in tools.list_tasks(api, setup.project_id, overdue=True)
    assert "Unassigned foundation work" not in tools.list_tasks(api, setup.project_id, overdue=True)
    assert "Crane breakdown" in tools.list_risks(api, setup.project_id, severity="high")
    health = tools.get_project_health(api, setup.project_id)
    assert "Health:" in health
    assert "overdue" in health


def test_members_cannot_write(client, setup):
    api = api_for(client, "ahmed@example.com", "member")
    with pytest.raises(ApiError, match="403"):
        tools.create_task(api, setup.project_id, "Nope")


def test_managers_can_create_and_update_tasks(client, setup):
    api = api_for(client, "manager@example.com", "manager")
    created = tools.create_task(api, setup.project_id, "Order cement", due_date="2026-12-20")
    task_id = int(created.split("#")[1].split()[0])
    assert "Order cement" in created
    assert "done" in tools.update_task(api, setup.project_id, task_id, status="done")
    task = client.get(f"/api/v1/projects/{setup.project_id}/tasks/{task_id}", headers=headers(setup.token)).json()
    assert task["status"] == "done"


def test_ask_project_includes_sources(client, setup, monkeypatch):
    reply = json.dumps({"found": True, "answer": "Port congestion [1].", "source_ids": [1]})
    provider = FakeProvider("ollama", reply=reply)
    monkeypatch.setattr(llm_router, "build_ollama", lambda: provider)
    result = tools.ask_project(api_for(client, "ahmed@example.com", "member"), setup.project_id, "Why is steel late?")
    assert "Port congestion" in result
    assert "delays.txt" in result
