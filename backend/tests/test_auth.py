from datetime import datetime, timedelta, timezone

import jwt

from app.core.config import settings

PASSWORD = "correct-horse-battery"


def login(client, portal, email, password=PASSWORD):
    return client.post(
        f"/api/v1/auth/login/{portal}", json={"email": email, "password": password}
    )


def auth_header(token):
    return {"Authorization": f"Bearer {token}"}


def test_login_success_and_me(client, make_user):
    make_user("admin@example.com", "admin")
    response = login(client, "admin", "admin@example.com")
    assert response.status_code == 200
    token = response.json()["access_token"]
    me = client.get("/api/v1/auth/me", headers=auth_header(token))
    assert me.status_code == 200
    assert me.json()["role"] == "admin"
    assert "password_hash" not in me.json()


def test_wrong_password_rejected(client, make_user):
    make_user("admin@example.com", "admin")
    assert login(client, "admin", "admin@example.com", "wrong-password-123").status_code == 401


def test_unknown_user_gets_same_error_as_wrong_password(client, make_user):
    make_user("admin@example.com", "admin")
    wrong = login(client, "admin", "admin@example.com", "wrong-password-123")
    unknown = login(client, "admin", "nobody@example.com")
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()


def test_wrong_portal_rejected(client, make_user):
    make_user("member@example.com", "member")
    assert login(client, "admin", "member@example.com").status_code == 401
    assert login(client, "member", "member@example.com").status_code == 200


def test_inactive_user_rejected(client, make_user):
    make_user("gone@example.com", "member", active=False)
    assert login(client, "member", "gone@example.com").status_code == 401


def test_me_requires_token(client):
    assert client.get("/api/v1/auth/me").status_code == 401


def test_tampered_token_rejected(client, make_user):
    make_user("admin@example.com", "admin")
    token = login(client, "admin", "admin@example.com").json()["access_token"]
    response = client.get("/api/v1/auth/me", headers=auth_header(token + "x"))
    assert response.status_code == 401


def test_expired_token_rejected(client, make_user):
    user = make_user("admin@example.com", "admin")
    token = jwt.encode(
        {
            "sub": str(user.id),
            "type": "access",
            "exp": datetime.now(timezone.utc) - timedelta(minutes=1),
        },
        settings.secret_key,
        algorithm=settings.jwt_algorithm,
    )
    assert client.get("/api/v1/auth/me", headers=auth_header(token)).status_code == 401


def test_admin_endpoint_enforces_roles(client, make_user):
    make_user("admin@example.com", "admin")
    make_user("member@example.com", "member")
    admin_token = login(client, "admin", "admin@example.com").json()["access_token"]
    member_token = login(client, "member", "member@example.com").json()["access_token"]
    assert client.get("/api/v1/admin/ping", headers=auth_header(admin_token)).status_code == 200
    assert client.get("/api/v1/admin/ping", headers=auth_header(member_token)).status_code == 403
    assert client.get("/api/v1/admin/ping").status_code == 401
