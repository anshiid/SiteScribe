import os
import tempfile

os.environ["SECRET_KEY"] = "test-secret-key-for-pytest-only-0123456789"
os.environ["DATABASE_URL"] = "sqlite://"
os.environ["RATE_LIMIT_ENABLED"] = "false"
os.environ["UPLOAD_DIR"] = tempfile.mkdtemp(prefix="sitescribe-test-")
os.environ["EMBEDDING_BACKEND"] = "hash"
os.environ["INDEX_DIR"] = tempfile.mkdtemp(prefix="sitescribe-index-test-")

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.security import hash_password
from app.db import models
from app.db.base import Base
from app.db.session import get_db
from app.main import app


@pytest.fixture()
def db_session():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    with session_factory() as session:
        yield session
    engine.dispose()


@pytest.fixture()
def client(db_session):
    def override():
        yield db_session

    app.dependency_overrides[get_db] = override
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture()
def make_user(db_session):
    def _make(email, role, password="correct-horse-battery", active=True):
        workspace = db_session.query(models.Workspace).first()
        if workspace is None:
            workspace = models.Workspace(name="Test Workspace")
            db_session.add(workspace)
            db_session.flush()
        user = models.User(
            workspace_id=workspace.id,
            email=email,
            full_name="Test User",
            password_hash=hash_password(password),
            role=role,
            is_active=active,
        )
        db_session.add(user)
        db_session.commit()
        return user

    return _make


@pytest.fixture(autouse=True)
def clean_search_indexes():
    from app.services.retrieval import vector_store

    vector_store.reset_all()
    yield


@pytest.fixture(autouse=True)
def ingest_inline(monkeypatch, db_session):
    from app.api.v1 import documents
    from app.services.ingestion.pipeline import process_document

    monkeypatch.setattr(
        documents, "run_ingestion_job", lambda document_id: process_document(db_session, document_id)
    )


@pytest.fixture(autouse=True)
def no_real_ocr(monkeypatch):
    from app.services.ingestion import extractors

    monkeypatch.setattr(extractors, "ocr_image", lambda image: "")


@pytest.fixture(autouse=True)
def no_real_whisper(monkeypatch):
    from app.services.ingestion import extractors
    from app.services.ingestion.transcribe import Segment, Transcript

    monkeypatch.setattr(
        extractors,
        "transcribe",
        lambda path, max_seconds=None: Transcript([Segment(0.0, 5.0, "Test speech")], "en", 5.0),
    )