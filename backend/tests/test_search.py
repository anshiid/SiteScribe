import pymupdf
import pytest

from app.services.ingestion.pipeline import process_document
from app.services.retrieval import vector_store
from tests.helpers import headers, token_for


@pytest.fixture(autouse=True)
def run_ingestion_inline(monkeypatch, db_session):
    from app.api.v1 import documents

    monkeypatch.setattr(
        documents, "run_ingestion_job", lambda document_id: process_document(db_session, document_id)
    )


@pytest.fixture()
def setup(client, make_user):
    make_user("manager@example.com", "manager")
    token = token_for(client, "manager", "manager@example.com")
    project = client.post("/api/v1/projects", json={"name": "Tower"}, headers=headers(token)).json()
    return token, project["id"]


def upload(client, token, project_id, filename, content):
    return client.post(
        f"/api/v1/projects/{project_id}/documents",
        files={"file": (filename, content, "application/octet-stream")},
        headers=headers(token),
    )


def make_pdf(text):
    pdf = pymupdf.open()
    pdf.new_page().insert_text((72, 72), text)
    data = pdf.tobytes()
    pdf.close()
    return data


def search(client, token, project_id, query, **extra):
    return client.post(
        f"/api/v1/projects/{project_id}/search",
        json={"query": query, **extra},
        headers=headers(token),
    )


def test_search_finds_relevant_chunk(client, setup):
    token, project_id = setup
    upload(client, token, project_id, "delays.txt", b"Steel delivery is delayed by two weeks because of port congestion.")
    upload(client, token, project_id, "kickoff.txt", b"The kickoff meeting was attended by Ahmed and Sara.")
    upload(client, token, project_id, "budget.txt", b"The approved budget for phase one is 2 million dirhams.")
    upload(client, token, project_id, "safety.txt", b"Safety training for all site workers is scheduled monthly.")
    hits = search(client, token, project_id, "why is the steel delivery delayed?").json()
    assert hits[0]["filename"] == "delays.txt"
    assert "port congestion" in hits[0]["text"]
    assert hits[0]["vector_rank"] is not None
    assert hits[0]["keyword_rank"] is not None


def test_pdf_hit_has_page_citation(client, setup):
    token, project_id = setup
    upload(client, token, project_id, "kickoff.pdf", make_pdf("Permit approval is expected on 15 December."))
    hit = search(client, token, project_id, "permit approval").json()[0]
    assert hit["page_number"] == 1
    assert hit["citation"] == "kickoff.pdf, p. 1"


def test_search_is_scoped_to_project(client, setup):
    token, project_id = setup
    other = client.post("/api/v1/projects", json={"name": "Other"}, headers=headers(token)).json()["id"]
    upload(client, token, project_id, "a.txt", b"Concrete pour scheduled for Monday.")
    assert search(client, token, other, "concrete pour").json() == []
    assert len(search(client, token, project_id, "concrete pour").json()) == 1


def test_search_requires_project_access(client, make_user, setup):
    _token, project_id = setup
    make_user("outsider@example.com", "member")
    outsider = token_for(client, "member", "outsider@example.com")
    assert search(client, outsider, project_id, "anything here").status_code == 404


def test_deleted_document_is_not_searchable(client, setup):
    token, project_id = setup
    doc_id = upload(client, token, project_id, "a.txt", b"Concrete pour scheduled for Monday.").json()["id"]
    assert len(search(client, token, project_id, "concrete pour").json()) == 1
    deleted = client.delete(f"/api/v1/projects/{project_id}/documents/{doc_id}", headers=headers(token))
    assert deleted.status_code == 204
    assert search(client, token, project_id, "concrete pour").json() == []


def test_reindex_restores_lost_vector_index(client, setup):
    token, project_id = setup
    upload(client, token, project_id, "a.txt", b"Crane inspection is due on Friday.")
    vector_store.reset_all()

    hit = search(client, token, project_id, "crane inspection").json()[0]
    assert hit["vector_rank"] is None
    assert hit["keyword_rank"] == 1

    response = client.post(f"/api/v1/projects/{project_id}/reindex", headers=headers(token))
    assert response.status_code == 200
    assert response.json()["chunks_indexed"] == 1
    assert search(client, token, project_id, "crane inspection").json()[0]["vector_rank"] == 1


def test_arabic_text_is_searchable(client, setup):
    token, project_id = setup
    text = "\u0627\u0644\u0645\u0642\u0627\u0648\u0644 \u0633\u064a\u0633\u0644\u0645 \u0627\u0644\u0645\u0648\u0642\u0639 \u063a\u062f\u0627"
    upload(client, token, project_id, "arabic.txt", text.encode("utf-8"))
    hits = search(client, token, project_id, "\u0627\u0644\u0645\u0642\u0627\u0648\u0644").json()
    assert len(hits) == 1
    assert hits[0]["keyword_rank"] == 1


def test_search_validates_input(client, setup):
    token, project_id = setup
    assert search(client, token, project_id, "a").status_code == 422
    assert search(client, token, project_id, "valid query", top_k=0).status_code == 422
    assert search(client, token, project_id, "valid query", top_k=21).status_code == 422
