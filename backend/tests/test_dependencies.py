import json
from types import SimpleNamespace

import pytest

from app.llm import router as llm_router
from app.services.analysis.graph import would_create_cycle
from app.services.extraction.dependencies import (
    parse_dependencies,
    run_dependency_extraction,
)
from tests.fakes import FakeProvider
from tests.helpers import headers, token_for
from tests.test_tasks import add_person, upload

TEXT = (
    b"Progress meeting. The electrical installation can only start after the ceiling work "
    b"is complete. Lighting material delivery is expected next week."
)
QUOTE = "The electrical installation can only start after the ceiling work is complete."


def reply(*dependencies):
    return json.dumps({"dependencies": list(dependencies)})


@pytest.fixture(autouse=True)
def dependency_extraction_inline(monkeypatch, db_session):
    from app.api.v1 import dependencies as dependencies_api

    monkeypatch.setattr(
        dependencies_api,
        "run_dependency_extraction_job",
        lambda run_id, prefer: run_dependency_extraction(db_session, run_id, prefer),
    )


@pytest.fixture()
def fake(monkeypatch):
    provider = FakeProvider("ollama")
    monkeypatch.setattr(llm_router, "build_ollama", lambda: provider)
    monkeypatch.setattr(llm_router, "build_ifm", lambda: FakeProvider("ifm"))
    return provider


def make_task(client, token, project_id, title):
    response = client.post(
        f"/api/v1/projects/{project_id}/tasks", json={"title": title}, headers=headers(token)
    )
    return response.json()["id"]


@pytest.fixture()
def setup(client, make_user, db_session):
    make_user("manager@example.com", "manager")
    token = token_for(client, "manager", "manager@example.com")
    project_id = client.post("/api/v1/projects", json={"name": "Tower"}, headers=headers(token)).json()["id"]
    add_person(db_session, project_id, "ahmed@example.com", "Ahmed Khan")
    doc_id = upload(client, token, project_id, "meeting.txt", TEXT).json()["id"]
    return SimpleNamespace(
        token=token,
        project_id=project_id,
        doc_id=doc_id,
        ceiling=make_task(client, token, project_id, "Complete ceiling work"),
        electrical=make_task(client, token, project_id, "Install electrical"),
        lighting=make_task(client, token, project_id, "Deliver lighting materials"),
    )


def url(s, path=""):
    return f"/api/v1/projects/{s.project_id}/dependencies{path}"


def link(client, s, task_id, depends_on_task_id, token=None):
    return client.post(
        url(s),
        json={"task_id": task_id, "depends_on_task_id": depends_on_task_id},
        headers=headers(token or s.token),
    )


def extract(client, s, token=None, **body):
    return client.post(
        f"/api/v1/projects/{s.project_id}/documents/{s.doc_id}/extract-dependencies",
        json=body,
        headers=headers(token or s.token),
    )


def links(client, s, token=None, **params):
    response = client.get(url(s), params=params, headers=headers(token or s.token))
    return response.json()


def runs(client, s):
    response = client.get(f"/api/v1/projects/{s.project_id}/extraction-runs", headers=headers(s.token))
    return response.json()


def review(client, s, ids, state="confirmed"):
    return client.post(
        url(s, "/review"), json={"ids": ids, "review_state": state}, headers=headers(s.token)
    )


def test_cycle_detection():
    edges = [(2, 1), (3, 2)]  # task 2 depends on 1, task 3 depends on 2
    assert would_create_cycle(edges, 1, 3)
    assert would_create_cycle(edges, 1, 2)
    assert would_create_cycle(edges, 5, 5)
    assert not would_create_cycle(edges, 3, 1)
    assert not would_create_cycle(edges, 4, 1)


def test_parse_dependencies_is_tolerant():
    assert parse_dependencies('{"dependencies": [{"task_id": 1}]}') == [{"task_id": 1}]
    assert parse_dependencies('Sure: {"dependencies": []} ok') == []
    assert parse_dependencies("not json") is None
    assert parse_dependencies('{"tasks": []}') is None


def test_manual_dependencies_are_validated(client, setup):
    created = link(client, setup, setup.electrical, setup.ceiling)
    assert created.status_code == 201
    body = created.json()
    assert body["task_title"] == "Install electrical"
    assert body["depends_on_title"] == "Complete ceiling work"
    assert body["review_state"] == "confirmed"
    assert body["source"] == "manual"

    assert link(client, setup, setup.electrical, setup.ceiling).status_code == 409
    assert link(client, setup, setup.ceiling, setup.electrical).status_code == 409  # loop
    assert link(client, setup, setup.ceiling, setup.ceiling).status_code == 400
    assert link(client, setup, setup.ceiling, 9999).status_code == 404

    assert client.delete(url(setup, f"/{body['id']}"), headers=headers(setup.token)).status_code == 204
    assert links(client, setup) == []
    assert link(client, setup, setup.ceiling, setup.electrical).status_code == 201


def test_extraction_creates_suggested_dependencies(client, setup, fake):
    fake.reply = reply({"task_id": setup.electrical, "depends_on_id": setup.ceiling, "quote": QUOTE})
    assert extract(client, setup).status_code == 202
    found = links(client, setup)
    assert len(found) == 1
    assert found[0]["review_state"] == "suggested"
    assert found[0]["source"] == "ai"
    assert found[0]["task_id"] == setup.electrical
    assert found[0]["depends_on_task_id"] == setup.ceiling
    assert found[0]["citation"] == "meeting.txt"
    run = runs(client, setup)[0]
    assert run["kind"] == "dependencies"
    assert run["status"] == "done"
    assert run["items_found"] == 1


def test_the_model_is_given_the_task_list(client, setup, fake):
    fake.reply = reply()
    extract(client, setup)
    prompt = fake.calls[-1][-1]["content"]
    assert f"{setup.electrical}: Install electrical" in prompt
    assert f"{setup.ceiling}: Complete ceiling work" in prompt
    assert prompt.count("</text>") == 1


def test_unsupported_unknown_and_looping_links_are_dropped(client, setup, fake):
    link(client, setup, setup.ceiling, setup.electrical)  # manual: ceiling depends on electrical
    fake.reply = reply(
        {"task_id": 9999, "depends_on_id": setup.ceiling, "quote": QUOTE},
        {"task_id": setup.electrical, "depends_on_id": setup.lighting, "quote": "A reactor exploded on site."},
        {"task_id": setup.lighting, "depends_on_id": setup.lighting, "quote": QUOTE},
        {"task_id": setup.electrical, "depends_on_id": setup.ceiling, "quote": QUOTE},
    )
    extract(client, setup)
    assert len(links(client, setup)) == 1  # only the manual link remains
    run = runs(client, setup)[0]
    assert run["items_found"] == 0
    assert run["dropped"] == 4


def test_rerun_keeps_reviewed_and_rejected_links(client, setup, fake):
    pair = {"task_id": setup.electrical, "depends_on_id": setup.ceiling, "quote": QUOTE}
    fake.reply = reply(pair)
    extract(client, setup)
    link_id = links(client, setup)[0]["id"]
    review(client, setup, [link_id], state="confirmed")
    extract(client, setup)
    found = links(client, setup)
    assert len(found) == 1
    assert found[0]["review_state"] == "confirmed"

    review(client, setup, [link_id], state="rejected")
    extract(client, setup)
    found = links(client, setup)
    assert len(found) == 1
    assert found[0]["review_state"] == "rejected"


def test_members_see_only_confirmed_links(client, setup, fake):
    fake.reply = reply({"task_id": setup.electrical, "depends_on_id": setup.ceiling, "quote": QUOTE})
    extract(client, setup)
    link_id = links(client, setup)[0]["id"]

    member = token_for(client, "member", "ahmed@example.com")
    assert links(client, setup, token=member) == []
    assert link(client, setup, setup.lighting, setup.ceiling, token=member).status_code == 403
    assert extract(client, setup, token=member).status_code == 403

    review(client, setup, [link_id])
    # confirmed, but the member owns neither task, so the link stays hidden from them
    assert links(client, setup, token=member) == []

    members = client.get(f"/api/v1/projects/{setup.project_id}/members", headers=headers(setup.token)).json()
    ahmed = next(m["id"] for m in members if m["email"] == "ahmed@example.com")
    for task_id in (setup.electrical, setup.ceiling):
        client.patch(
            f"/api/v1/projects/{setup.project_id}/tasks/{task_id}",
            json={"owner_user_id": ahmed},
            headers=headers(setup.token),
        )
    assert len(links(client, setup, token=member)) == 1


def test_extraction_needs_at_least_two_tasks(client, make_user, fake):
    make_user("manager@example.com", "manager")
    token = token_for(client, "manager", "manager@example.com")
    project_id = client.post("/api/v1/projects", json={"name": "Empty"}, headers=headers(token)).json()["id"]
    doc_id = upload(client, token, project_id, "a.txt", TEXT).json()["id"]
    response = client.post(
        f"/api/v1/projects/{project_id}/documents/{doc_id}/extract-dependencies",
        json={},
        headers=headers(token),
    )
    assert response.status_code == 202
    assert fake.calls == []


def test_review_does_not_bring_back_links_that_would_loop(client, setup):
    first = link(client, setup, setup.electrical, setup.ceiling).json()["id"]
    review(client, setup, [first], state="rejected")
    assert link(client, setup, setup.ceiling, setup.electrical).status_code == 201
    result = review(client, setup, [first], state="confirmed")
    assert result.json() == {"updated": 0, "skipped": 1}


def test_provider_failure_marks_the_run_failed(client, setup, fake):
    fake.error = "ollama request failed (ConnectError)"
    assert extract(client, setup).status_code == 202
    run = runs(client, setup)[0]
    assert run["status"] == "failed"
    assert "ConnectError" in run["error"]


def test_external_ai_is_refused_when_disabled(client, setup, fake):
    assert extract(client, setup, provider="external").status_code == 403


def test_title_coverage_ignores_small_words_and_word_endings():
    from app.services.extraction.verify import title_coverage

    quote = "Piling work cannot start until the building permit is approved."
    assert title_coverage("Start piling work", quote) == 1.0
    assert title_coverage("Obtain the building permit approval", quote) == 0.75
    assert title_coverage("Submit building permit application", quote) == 0.5
    assert title_coverage("Order steel", quote) == 0.0


def test_a_quote_that_does_not_mention_both_tasks_is_dropped(client, setup, fake):
    fake.reply = reply({"task_id": setup.lighting, "depends_on_id": setup.ceiling, "quote": QUOTE})
    extract(client, setup)
    assert links(client, setup) == []
    run = runs(client, setup)[0]
    assert run["items_found"] == 0
    assert run["dropped"] == 1


def test_a_weaker_prerequisite_for_the_same_sentence_is_dropped(client, setup, fake):
    weaker = make_task(client, setup.token, setup.project_id, "Finish ceiling work")
    fake.reply = reply(
        {"task_id": setup.electrical, "depends_on_id": setup.ceiling, "quote": QUOTE},
        {"task_id": setup.electrical, "depends_on_id": weaker, "quote": QUOTE},
    )
    extract(client, setup)
    found = links(client, setup)
    assert len(found) == 1
    assert found[0]["depends_on_task_id"] == setup.ceiling
    assert runs(client, setup)[0]["dropped"] == 1
