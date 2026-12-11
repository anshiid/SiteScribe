import io
import zipfile
from pathlib import Path

import pymupdf
import pytest
from docx import Document as DocxDocument

from app.core.config import settings
from app.db import models
from app.services.ingestion.pipeline import process_document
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


def make_pdf(text="Kickoff meeting. Ahmed will deliver the permit by 15 December."):
    pdf = pymupdf.open()
    page = pdf.new_page()
    if text:
        page.insert_text((72, 72), text)
    data = pdf.tobytes()
    pdf.close()
    return data


def make_docx(text):
    buffer = io.BytesIO()
    document = DocxDocument()
    document.add_paragraph(text)
    document.save(buffer)
    return buffer.getvalue()


def upload(client, token, project_id, filename, content, doc_type="document"):
    return client.post(
        f"/api/v1/projects/{project_id}/documents",
        files={"file": (filename, content, "application/octet-stream")},
        data={"doc_type": doc_type},
        headers=headers(token),
    )


def doc_url(project_id):
    return f"/api/v1/projects/{project_id}/documents"


def test_pdf_upload_is_processed_into_chunks(client, setup):
    token, project_id = setup
    response = upload(client, token, project_id, "kickoff.pdf", make_pdf())
    assert response.status_code == 202
    doc_id = response.json()["id"]
    detail = client.get(f"{doc_url(project_id)}/{doc_id}", headers=headers(token)).json()
    assert detail["status"] == "ready"
    assert detail["chunk_count"] >= 1
    assert detail["page_count"] == 1
    chunks = client.get(f"{doc_url(project_id)}/{doc_id}/chunks", headers=headers(token)).json()
    assert "permit" in chunks[0]["text"]
    assert chunks[0]["page_number"] == 1


def test_docx_txt_and_markdown_are_supported(client, setup):
    token, project_id = setup
    files = [
        ("plan.docx", make_docx("Site inspection is due on 3 January.")),
        ("notes.txt", b"Ahmed will order steel."),
        ("notes.md", b"# Risks\n\nSteel delivery may slip."),
    ]
    for name, content in files:
        response = upload(client, token, project_id, name, content)
        assert response.status_code == 202, name
        doc_id = response.json()["id"]
        detail = client.get(f"{doc_url(project_id)}/{doc_id}", headers=headers(token)).json()
        assert detail["status"] == "ready", name


def test_invalid_uploads_are_rejected(client, setup):
    token, project_id = setup
    not_a_docx = io.BytesIO()
    with zipfile.ZipFile(not_a_docx, "w") as archive:
        archive.writestr("hello.txt", "hi")
    assert upload(client, token, project_id, "run.exe", b"MZ").status_code == 415
    assert upload(client, token, project_id, "fake.pdf", b"just text").status_code == 415
    assert upload(client, token, project_id, "fake.docx", b"not a zip").status_code == 415
    assert upload(client, token, project_id, "empty.docx", not_a_docx.getvalue()).status_code == 415
    assert upload(client, token, project_id, "latin.txt", "caf\xe9".encode("latin-1")).status_code == 415
    assert upload(client, token, project_id, "nul.txt", b"abc\x00def").status_code == 415
    assert upload(client, token, project_id, "empty.txt", b"").status_code == 400


def test_oversized_upload_rejected(client, setup, monkeypatch):
    token, project_id = setup
    monkeypatch.setattr(settings, "max_upload_mb", 1)
    data = b"a" * (2 * 1024 * 1024)
    assert upload(client, token, project_id, "big.txt", data).status_code == 413


def test_duplicate_upload_rejected(client, setup):
    token, project_id = setup
    assert upload(client, token, project_id, "a.txt", b"same content").status_code == 202
    assert upload(client, token, project_id, "b.txt", b"same content").status_code == 409


def test_filename_is_sanitized(client, setup, db_session):
    token, project_id = setup
    response = upload(client, token, project_id, "../../evil.txt", b"hello there")
    assert response.status_code == 202
    assert response.json()["filename"] == "evil.txt"
    document = db_session.get(models.Document, response.json()["id"])
    assert "evil" not in document.stored_path
    assert ".." not in document.stored_path


def test_pdf_without_text_fails_with_clear_message(client, setup):
    token, project_id = setup
    doc_id = upload(client, token, project_id, "scan.pdf", make_pdf(text=None)).json()["id"]
    detail = client.get(f"{doc_url(project_id)}/{doc_id}", headers=headers(token)).json()
    assert detail["status"] == "failed"
    assert "No readable text" in detail["error"]


def test_corrupt_pdf_fails_cleanly(client, setup):
    token, project_id = setup
    content = b"%PDF-1.4\nthis is not really a pdf"
    doc_id = upload(client, token, project_id, "broken.pdf", content).json()["id"]
    detail = client.get(f"{doc_url(project_id)}/{doc_id}", headers=headers(token)).json()
    assert detail["status"] == "failed"
    assert detail["error"]


def test_document_access_follows_project_membership(client, make_user, setup):
    token, project_id = setup
    make_user("outsider@example.com", "member")
    insider = make_user("insider@example.com", "member")
    client.post(
        f"/api/v1/projects/{project_id}/members",
        json={"user_id": insider.id},
        headers=headers(token),
    )
    outsider_token = token_for(client, "member", "outsider@example.com")
    insider_token = token_for(client, "member", "insider@example.com")

    assert upload(client, outsider_token, project_id, "a.txt", b"hello world").status_code == 404
    assert client.get(doc_url(project_id), headers=headers(outsider_token)).status_code == 404

    uploaded = upload(client, insider_token, project_id, "a.txt", b"hello world")
    assert uploaded.status_code == 202
    doc_id = uploaded.json()["id"]
    assert client.delete(f"{doc_url(project_id)}/{doc_id}", headers=headers(insider_token)).status_code == 403


def test_reprocess_does_not_duplicate_chunks(client, setup):
    token, project_id = setup
    doc_id = upload(client, token, project_id, "kickoff.pdf", make_pdf()).json()["id"]
    url = f"{doc_url(project_id)}/{doc_id}"
    before = client.get(url, headers=headers(token)).json()["chunk_count"]
    assert client.post(f"{url}/reprocess", headers=headers(token)).status_code == 202
    after = client.get(url, headers=headers(token)).json()
    assert after["status"] == "ready"
    assert after["chunk_count"] == before
    chunks = client.get(f"{url}/chunks?limit=100", headers=headers(token)).json()
    assert len(chunks) == before


def test_delete_removes_document_chunks_and_file(client, setup, db_session):
    token, project_id = setup
    doc_id = upload(client, token, project_id, "kickoff.pdf", make_pdf()).json()["id"]
    document = db_session.get(models.Document, doc_id)
    path = Path(settings.upload_dir) / document.stored_path
    assert path.exists()

    url = f"{doc_url(project_id)}/{doc_id}"
    assert client.delete(url, headers=headers(token)).status_code == 204
    assert not path.exists()
    assert client.get(url, headers=headers(token)).status_code == 404
    assert db_session.query(models.DocumentChunk).filter_by(document_id=doc_id).count() == 0
