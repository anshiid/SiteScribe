from app.main import MAX_BODY_BYTES, MAX_UPLOAD_BODY_BYTES, body_limit_for


def test_only_document_uploads_get_the_larger_body_limit():
    assert MAX_UPLOAD_BODY_BYTES > MAX_BODY_BYTES
    assert body_limit_for("POST", "/api/v1/projects/3/documents") == MAX_UPLOAD_BODY_BYTES
    assert body_limit_for("POST", "/api/v1/projects/3/documents/") == MAX_UPLOAD_BODY_BYTES
    assert body_limit_for("GET", "/api/v1/projects/3/documents") == MAX_BODY_BYTES
    assert body_limit_for("POST", "/api/v1/projects/3/documents/5/reprocess") == MAX_BODY_BYTES
    assert body_limit_for("POST", "/api/v1/projects/3/tasks") == MAX_BODY_BYTES
    assert body_limit_for("POST", "/api/v1/auth/login/admin") == MAX_BODY_BYTES
