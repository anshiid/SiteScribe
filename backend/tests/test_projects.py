from app.core.security import hash_password
from app.db import models
from tests.helpers import PASSWORD, headers, token_for


def create_project(client, token, name="Tower A", **extra):
    return client.post("/api/v1/projects", json={"name": name, **extra}, headers=headers(token))


def make_outsider(db_session, role="member"):
    workspace = models.Workspace(name="Other Company")
    db_session.add(workspace)
    db_session.flush()
    user = models.User(
        workspace_id=workspace.id,
        email="outsider@example.com",
        full_name="Outsider",
        password_hash=hash_password(PASSWORD),
        role=role,
    )
    db_session.add(user)
    db_session.commit()
    return user


def test_manager_creates_project_and_is_member(client, make_user):
    make_user("manager@example.com", "manager")
    token = token_for(client, "manager", "manager@example.com")
    created = create_project(client, token, description="Phase 1")
    assert created.status_code == 201
    listing = client.get("/api/v1/projects", headers=headers(token)).json()
    assert [p["name"] for p in listing] == ["Tower A"]


def test_member_cannot_create_project(client, make_user):
    make_user("member@example.com", "member")
    token = token_for(client, "member", "member@example.com")
    assert create_project(client, token).status_code == 403


def test_members_only_see_their_projects(client, make_user):
    make_user("manager@example.com", "manager")
    member = make_user("member@example.com", "member")
    manager_token = token_for(client, "manager", "manager@example.com")
    visible = create_project(client, manager_token, "Visible").json()
    hidden = create_project(client, manager_token, "Hidden").json()
    client.post(
        f"/api/v1/projects/{visible['id']}/members",
        json={"user_id": member.id},
        headers=headers(manager_token),
    )

    member_token = token_for(client, "member", "member@example.com")
    names = [p["name"] for p in client.get("/api/v1/projects", headers=headers(member_token)).json()]
    assert names == ["Visible"]
    assert client.get(f"/api/v1/projects/{visible['id']}", headers=headers(member_token)).status_code == 200
    assert client.get(f"/api/v1/projects/{hidden['id']}", headers=headers(member_token)).status_code == 404


def test_admin_sees_all_projects(client, make_user):
    make_user("admin@example.com", "admin")
    make_user("manager@example.com", "manager")
    manager_token = token_for(client, "manager", "manager@example.com")
    create_project(client, manager_token, "One")
    create_project(client, manager_token, "Two")
    admin_token = token_for(client, "admin", "admin@example.com")
    assert len(client.get("/api/v1/projects", headers=headers(admin_token)).json()) == 2


def test_only_project_managers_can_update(client, make_user):
    make_user("manager@example.com", "manager")
    make_user("other@example.com", "manager")
    member = make_user("member@example.com", "member")
    manager = token_for(client, "manager", "manager@example.com")
    other = token_for(client, "manager", "other@example.com")
    member_token = token_for(client, "member", "member@example.com")
    project = create_project(client, manager).json()
    url = f"/api/v1/projects/{project['id']}"
    client.post(f"{url}/members", json={"user_id": member.id}, headers=headers(manager))

    assert client.patch(url, json={"status": "on_hold"}, headers=headers(member_token)).status_code == 403
    assert client.patch(url, json={"status": "on_hold"}, headers=headers(other)).status_code == 404
    updated = client.patch(url, json={"status": "on_hold"}, headers=headers(manager))
    assert updated.status_code == 200
    assert updated.json()["status"] == "on_hold"
    assert client.patch(url, json={"name": None}, headers=headers(manager)).status_code == 422
    assert client.patch(url, json={"status": "bogus"}, headers=headers(manager)).status_code == 422


def test_other_workspace_cannot_access_projects(client, make_user, db_session):
    make_user("manager@example.com", "manager")
    make_outsider(db_session, role="admin")
    manager_token = token_for(client, "manager", "manager@example.com")
    project = create_project(client, manager_token).json()
    outsider_token = token_for(client, "admin", "outsider@example.com")
    assert client.get(f"/api/v1/projects/{project['id']}", headers=headers(outsider_token)).status_code == 404
    assert client.get("/api/v1/projects", headers=headers(outsider_token)).json() == []


def test_add_and_remove_members(client, make_user, db_session):
    make_user("manager@example.com", "manager")
    member = make_user("member@example.com", "member")
    outsider = make_outsider(db_session)
    token = token_for(client, "manager", "manager@example.com")
    project = create_project(client, token).json()
    url = f"/api/v1/projects/{project['id']}/members"

    assert client.post(url, json={"user_id": member.id}, headers=headers(token)).status_code == 201
    assert client.post(url, json={"user_id": member.id}, headers=headers(token)).status_code == 409
    assert client.post(url, json={"user_id": outsider.id}, headers=headers(token)).status_code == 404
    emails = {u["email"] for u in client.get(url, headers=headers(token)).json()}
    assert emails == {"manager@example.com", "member@example.com"}
    assert client.delete(f"{url}/{member.id}", headers=headers(token)).status_code == 204
    assert client.delete(f"{url}/{member.id}", headers=headers(token)).status_code == 404


def test_user_list_visibility(client, make_user):
    make_user("admin@example.com", "admin")
    make_user("manager@example.com", "manager")
    make_user("member@example.com", "member")
    make_user("gone@example.com", "member", active=False)
    manager_token = token_for(client, "manager", "manager@example.com")
    admin_token = token_for(client, "admin", "admin@example.com")
    manager_view = {u["email"] for u in client.get("/api/v1/users", headers=headers(manager_token)).json()}
    admin_view = {u["email"] for u in client.get("/api/v1/users", headers=headers(admin_token)).json()}
    assert manager_view == {"member@example.com"}
    assert admin_view == {
        "admin@example.com",
        "manager@example.com",
        "member@example.com",
        "gone@example.com",
    }


def test_admin_deactivates_user_and_sessions_end(client, make_user):
    admin = make_user("admin@example.com", "admin")
    member = make_user("member@example.com", "member")
    make_user("manager@example.com", "manager")
    admin_token = token_for(client, "admin", "admin@example.com")
    member_token = token_for(client, "member", "member@example.com")
    url = f"/api/v1/users/{member.id}"

    manager_token = token_for(client, "manager", "manager@example.com")
    assert client.patch(url, json={"is_active": False}, headers=headers(manager_token)).status_code == 403
    assert client.patch(f"/api/v1/users/{admin.id}", json={"is_active": False}, headers=headers(admin_token)).status_code == 400

    response = client.patch(url, json={"is_active": False}, headers=headers(admin_token))
    assert response.status_code == 200
    assert response.json()["is_active"] is False
    assert client.get("/api/v1/auth/me", headers=headers(member_token)).status_code == 401
    relogin = client.post(
        "/api/v1/auth/login/member", json={"email": "member@example.com", "password": PASSWORD}
    )
    assert relogin.status_code == 401
