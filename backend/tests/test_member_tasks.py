from types import SimpleNamespace

import pytest

from app.db import models
from app.services.agent.tools import ToolContext, run_read_tool
from tests.helpers import headers, token_for
from tests.test_tasks import add_person


@pytest.fixture()
def setup(client, make_user, db_session):
    boss = make_user("manager@example.com", "manager")
    manager = token_for(client, "manager", "manager@example.com")
    project_id = client.post("/api/v1/projects", json={"name": "Tower"}, headers=headers(manager)).json()["id"]
    ahmed = add_person(db_session, project_id, "ahmed@example.com", "Ahmed Khan")
    sara = add_person(db_session, project_id, "sara@example.com", "Sara Ali")
    base = f"/api/v1/projects/{project_id}"

    def task(title, owner=None, due="2020-01-01"):
        body = {"title": title, "due_date": due}
        if owner is not None:
            body["owner_user_id"] = owner.id
        response = client.post(f"{base}/tasks", json=body, headers=headers(manager))
        assert response.status_code == 201
        return response.json()["id"]

    ids = SimpleNamespace(
        ahmed_one=task("Ahmed first job", ahmed),
        ahmed_two=task("Ahmed second job", ahmed, due="2099-01-01"),
        sara_one=task("Sara job", sara),
        nobody=task("Unowned job"),
    )
    for dependent, predecessor in ((ids.ahmed_two, ids.ahmed_one), (ids.ahmed_two, ids.sara_one)):
        link = {"task_id": dependent, "depends_on_task_id": predecessor}
        assert client.post(f"{base}/dependencies", json=link, headers=headers(manager)).status_code == 201
    return SimpleNamespace(
        client=client,
        base=base,
        project_id=project_id,
        manager=manager,
        boss=boss,
        ahmed=ahmed,
        sara=sara,
        ids=ids,
        member=token_for(client, "member", "ahmed@example.com"),
    )


def get(s, path, token=None):
    return s.client.get(f"{s.base}{path}", headers=headers(token or s.manager))


def titles(rows):
    return [row["title"] for row in rows]


def test_a_member_sees_only_their_own_tasks(setup):
    assert titles(get(setup, "/tasks", setup.member).json()) == ["Ahmed first job", "Ahmed second job"]
    assert len(get(setup, "/tasks").json()) == 4


def test_filters_cannot_widen_what_a_member_sees(setup):
    assert get(setup, f"/tasks?owner_id={setup.sara.id}", setup.member).json() == []
    assert get(setup, "/tasks?overdue=true", setup.member).json() != get(setup, "/tasks?overdue=true").json()
    assert titles(get(setup, "/tasks?overdue=true", setup.member).json()) == ["Ahmed first job"]


def test_a_member_cannot_open_someone_elses_task(setup):
    assert get(setup, f"/tasks/{setup.ids.ahmed_one}", setup.member).status_code == 200
    assert get(setup, f"/tasks/{setup.ids.sara_one}", setup.member).status_code == 404
    assert get(setup, f"/tasks/{setup.ids.nobody}", setup.member).status_code == 404


def test_members_only_see_links_between_their_own_tasks(setup):
    mine = get(setup, "/dependencies", setup.member).json()
    assert [(link["task_id"], link["depends_on_task_id"]) for link in mine] == [
        (setup.ids.ahmed_two, setup.ids.ahmed_one)
    ]
    assert len(get(setup, "/dependencies").json()) == 2


def test_health_and_timeline_only_cover_a_members_own_tasks(setup):
    health = get(setup, "/health", setup.member).json()
    assert titles(health["overdue"]) == ["Ahmed first job"]
    assert "Sara job" not in str(health)
    assert "Unowned job" not in str(health)
    timeline = get(setup, "/timeline", setup.member).json()
    assert sorted(item["id"] for item in timeline["items"]) == sorted([setup.ids.ahmed_one, setup.ids.ahmed_two])
    managers_view = titles(get(setup, "/health").json()["overdue"])
    assert {"Ahmed first job", "Sara job", "Unowned job"} <= set(managers_view)


def test_the_digest_for_a_member_lists_only_their_tasks(setup):
    digest = setup.client.get("/api/v1/digest", headers=headers(setup.member)).json()
    overdue = [task["title"] for project in digest["projects"] for task in project["overdue"]]
    assert overdue == ["Ahmed first job"]
    assert "Sara job" not in digest["text"]


def test_assistant_lookups_follow_the_same_rule(setup, db_session):
    project = db_session.get(models.Project, setup.project_id)
    member = ToolContext(db=db_session, user=setup.ahmed, project=project)
    tasks = run_read_tool(member, "list_tasks", {})
    assert "Ahmed first job" in tasks
    assert "Sara job" not in tasks
    assert "Unowned job" not in tasks
    assert "Sara job" not in run_read_tool(member, "get_project_health", {})
    manager = ToolContext(db=db_session, user=setup.boss, project=project)
    assert "Sara job" in run_read_tool(manager, "list_tasks", {})
