from datetime import date
from types import SimpleNamespace

import pytest

from app.db import models
from tests.helpers import headers, token_for
from tests.test_tasks import add_person

AS_OF = "2026-12-10"


def make_task(client, token, project_id, title, due=None):
    body = {"title": title}
    if due:
        body["due_date"] = due
    response = client.post(f"/api/v1/projects/{project_id}/tasks", json=body, headers=headers(token))
    return response.json()["id"]


@pytest.fixture()
def setup(client, make_user, db_session):
    make_user("manager@example.com", "manager")
    token = token_for(client, "manager", "manager@example.com")
    project_id = client.post("/api/v1/projects", json={"name": "Tower"}, headers=headers(token)).json()["id"]
    add_person(db_session, project_id, "ahmed@example.com", "Ahmed Khan")
    first = make_task(client, token, project_id, "Overdue job", "2026-12-01")
    second = make_task(client, token, project_id, "Later job", "2026-12-20")
    third = make_task(client, token, project_id, "Undated job")
    client.post(
        f"/api/v1/projects/{project_id}/dependencies",
        json={"task_id": second, "depends_on_task_id": first},
        headers=headers(token),
    )
    # An unreviewed AI suggestion must never affect the score.
    project = db_session.get(models.Project, project_id)
    db_session.add(
        models.Task(
            workspace_id=project.workspace_id,
            project_id=project_id,
            title="Suggested and overdue",
            due_date=date(2026, 11, 1),
            source="ai",
            review_state="suggested",
        )
    )
    db_session.commit()
    return SimpleNamespace(token=token, project_id=project_id, first=first, second=second, third=third)


def get(client, s, path, token=None, **params):
    return client.get(
        f"/api/v1/projects/{s.project_id}/{path}",
        params={"as_of": AS_OF, **params},
        headers=headers(token or s.token),
    )


def test_health_uses_only_confirmed_data(client, setup):
    health = get(client, setup, "health").json()
    assert health["status"] == "green"
    assert health["score"] == 89
    assert health["task_counts"]["total"] == 3
    assert health["task_counts"]["overdue"] == 1
    assert [d["reason"] for d in health["deductions"]] == [
        "Overdue tasks",
        "Tasks at risk through dependencies",
    ]
    kinds = {signal["kind"] for signal in health["signals"]}
    assert kinds == {"overdue", "at_risk", "no_due_date"}
    assert health["overdue"][0]["title"] == "Overdue job"
    assert health["overdue"][0]["days_overdue"] == 9
    assert health["workload"][0] == {"owner": "Unassigned", "open_tasks": 3, "overdue_tasks": 1}


def test_what_if_date_changes_the_result(client, setup):
    later = client.get(
        f"/api/v1/projects/{setup.project_id}/health",
        params={"as_of": "2027-01-15"},
        headers=headers(setup.token),
    ).json()
    assert later["task_counts"]["overdue"] == 2
    assert later["score"] < 89


def test_timeline_has_dated_tasks_edges_and_layers(client, setup):
    timeline = get(client, setup, "timeline").json()
    assert [item["title"] for item in timeline["items"]] == ["Overdue job", "Later job"]
    first, second = timeline["items"]
    assert first["overdue"] is True and first["layer"] == 0
    assert second["at_risk"] is True and second["layer"] == 1
    assert timeline["start"] == "2026-12-01"
    assert timeline["end"] == "2026-12-20"
    assert timeline["undated_task_ids"] == [setup.third]
    assert len(timeline["edges"]) == 1
    assert timeline["edges"][0]["task_id"] == setup.second


def test_members_can_view_but_outsiders_cannot(client, make_user, setup):
    member = token_for(client, "member", "ahmed@example.com")
    assert get(client, setup, "health", token=member).status_code == 200
    assert get(client, setup, "timeline", token=member).status_code == 200
    make_user("outsider@example.com", "member")
    outsider = token_for(client, "member", "outsider@example.com")
    assert get(client, setup, "health", token=outsider).status_code == 404
    assert get(client, setup, "timeline", token=outsider).status_code == 404


def test_an_empty_project_has_no_score(client, make_user):
    make_user("manager@example.com", "manager")
    token = token_for(client, "manager", "manager@example.com")
    project_id = client.post("/api/v1/projects", json={"name": "Empty"}, headers=headers(token)).json()["id"]
    health = client.get(f"/api/v1/projects/{project_id}/health", headers=headers(token)).json()
    assert health["status"] == "no_data"
    assert health["score"] is None
