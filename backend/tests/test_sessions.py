from app.core.rate_limit import limiter

PASSWORD = "correct-horse-battery"


def login(client, email="a@example.com", password=PASSWORD):
    return client.post("/api/v1/auth/login/admin", json={"email": email, "password": password})


def test_refresh_rotates_token(client, make_user):
    make_user("a@example.com", "admin")
    assert login(client).status_code == 200
    first = client.cookies.get("refresh_token")
    assert first
    response = client.post("/api/v1/auth/refresh")
    assert response.status_code == 200
    assert response.json()["access_token"]
    assert client.cookies.get("refresh_token") != first


def test_refresh_without_cookie_rejected(client):
    assert client.post("/api/v1/auth/refresh").status_code == 401


def test_reused_refresh_token_revokes_whole_session(client, make_user):
    make_user("a@example.com", "admin")
    login(client)
    old = client.cookies.get("refresh_token")
    assert client.post("/api/v1/auth/refresh").status_code == 200
    new = client.cookies.get("refresh_token")

    replay = client.post("/api/v1/auth/refresh", headers={"Cookie": f"refresh_token={old}"})
    assert replay.status_code == 401
    after = client.post("/api/v1/auth/refresh", headers={"Cookie": f"refresh_token={new}"})
    assert after.status_code == 401


def test_logout_revokes_refresh_token(client, make_user):
    make_user("a@example.com", "admin")
    login(client)
    token = client.cookies.get("refresh_token")
    assert client.post("/api/v1/auth/logout").status_code == 204
    response = client.post("/api/v1/auth/refresh", headers={"Cookie": f"refresh_token={token}"})
    assert response.status_code == 401


def test_deactivated_user_cannot_refresh(client, make_user, db_session):
    user = make_user("a@example.com", "admin")
    login(client)
    user.is_active = False
    db_session.commit()
    assert client.post("/api/v1/auth/refresh").status_code == 401


def test_login_is_rate_limited(client, make_user):
    make_user("a@example.com", "admin")
    limiter.enabled = True
    limiter.reset()
    try:
        codes = [login(client, password="wrong-password-123").status_code for _ in range(12)]
    finally:
        limiter.enabled = False
        limiter.reset()
    assert 429 in codes


def test_security_headers_present(client):
    response = client.get("/api/v1/health")
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["cache-control"] == "no-store"
