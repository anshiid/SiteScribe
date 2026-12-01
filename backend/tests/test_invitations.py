from datetime import datetime, timedelta, timezone

from app.db import models

PASSWORD = "correct-horse-battery"
NEW_PASSWORD = "a-brand-new-password"


def token_for(client, portal, email):
    response = client.post(
        f"/api/v1/auth/login/{portal}", json={"email": email, "password": PASSWORD}
    )
    assert response.status_code == 200
    return response.json()["access_token"]


def headers(token):
    return {"Authorization": f"Bearer {token}"}


def send_invite(client, token, email, role="member", project_id=None):
    return client.post(
        "/api/v1/invitations",
        json={"email": email, "role": role, "project_id": project_id},
        headers=headers(token),
    )


def raw_token(response):
    return response.json()["invite_link"].split("token=")[1]


def accept(client, token, password=NEW_PASSWORD):
    return client.post(
        "/api/v1/invitations/accept",
        json={"token": token, "full_name": "New Person", "password": password},
    )


def test_admin_invites_manager_who_can_then_log_in(client, make_user):
    make_user("admin@example.com", "admin")
    admin = token_for(client, "admin", "admin@example.com")
    created = send_invite(client, admin, "boss@example.com", role="manager")
    assert created.status_code == 201
    assert "token_hash" not in created.json()
    accepted = accept(client, raw_token(created))
    assert accepted.status_code == 201
    assert accepted.json()["role"] == "manager"
    login = client.post(
        "/api/v1/auth/login/manager",
        json={"email": "boss@example.com", "password": NEW_PASSWORD},
    )
    assert login.status_code == 200


def test_manager_can_only_invite_members(client, make_user):
    make_user("manager@example.com", "manager")
    manager = token_for(client, "manager", "manager@example.com")
    assert send_invite(client, manager, "x@example.com", role="manager").status_code == 403
    assert send_invite(client, manager, "y@example.com", role="admin").status_code == 403
    assert send_invite(client, manager, "z@example.com", role="member").status_code == 201


def test_member_cannot_invite(client, make_user):
    make_user("member@example.com", "member")
    member = token_for(client, "member", "member@example.com")
    assert send_invite(client, member, "x@example.com").status_code == 403


def test_invitation_is_single_use(client, make_user):
    make_user("admin@example.com", "admin")
    admin = token_for(client, "admin", "admin@example.com")
    token = raw_token(send_invite(client, admin, "new@example.com"))
    assert accept(client, token).status_code == 201
    assert accept(client, token).status_code == 400


def test_expired_invitation_rejected(client, make_user, db_session):
    make_user("admin@example.com", "admin")
    admin = token_for(client, "admin", "admin@example.com")
    created = send_invite(client, admin, "new@example.com")
    invitation = db_session.query(models.Invitation).one()
    invitation.expires_at = datetime.now(timezone.utc) - timedelta(hours=1)
    db_session.commit()
    assert accept(client, raw_token(created)).status_code == 400


def test_unknown_token_rejected(client):
    assert accept(client, "x" * 40).status_code == 400


def test_weak_password_rejected(client, make_user):
    make_user("admin@example.com", "admin")
    admin = token_for(client, "admin", "admin@example.com")
    token = raw_token(send_invite(client, admin, "new@example.com"))
    assert accept(client, token, password="short").status_code == 422


def test_cannot_invite_existing_user(client, make_user):
    make_user("admin@example.com", "admin")
    admin = token_for(client, "admin", "admin@example.com")
    assert send_invite(client, admin, "admin@example.com").status_code == 409


def test_manager_invites_only_to_own_projects(client, make_user, db_session):
    admin = make_user("admin@example.com", "admin")
    manager = make_user("manager@example.com", "manager")
    project = models.Project(workspace_id=manager.workspace_id, name="Tower", created_by=admin.id)
    db_session.add(project)
    db_session.commit()
    token = token_for(client, "manager", "manager@example.com")

    assert send_invite(client, token, "new@example.com", project_id=project.id).status_code == 403

    db_session.add(models.ProjectMember(project_id=project.id, user_id=manager.id))
    db_session.commit()
    created = send_invite(client, token, "new@example.com", project_id=project.id)
    assert created.status_code == 201
    accepted = accept(client, raw_token(created))
    membership = (
        db_session.query(models.ProjectMember)
        .filter_by(user_id=accepted.json()["id"], project_id=project.id)
        .one_or_none()
    )
    assert membership is not None


def test_project_from_another_workspace_not_found(client, make_user, db_session):
    admin = make_user("admin@example.com", "admin")
    other = models.Workspace(name="Other")
    db_session.add(other)
    db_session.flush()
    project = models.Project(workspace_id=other.id, name="Secret", created_by=admin.id)
    db_session.add(project)
    db_session.commit()
    token = token_for(client, "admin", "admin@example.com")
    assert send_invite(client, token, "new@example.com", project_id=project.id).status_code == 404


def test_manager_sees_and_revokes_only_own_invitations(client, make_user):
    make_user("admin@example.com", "admin")
    make_user("manager@example.com", "manager")
    admin = token_for(client, "admin", "admin@example.com")
    manager = token_for(client, "manager", "manager@example.com")
    send_invite(client, admin, "a@example.com")
    mine = send_invite(client, manager, "b@example.com")

    manager_list = client.get("/api/v1/invitations", headers=headers(manager)).json()
    assert [i["email"] for i in manager_list] == ["b@example.com"]
    admin_list = client.get("/api/v1/invitations", headers=headers(admin)).json()
    assert len(admin_list) == 2

    theirs = next(i for i in admin_list if i["email"] == "a@example.com")
    assert client.delete(f"/api/v1/invitations/{theirs['id']}", headers=headers(manager)).status_code == 404
    assert client.delete(f"/api/v1/invitations/{mine.json()['id']}", headers=headers(manager)).status_code == 204
