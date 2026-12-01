PASSWORD = "correct-horse-battery"


def token_for(client, portal, email, password=PASSWORD):
    response = client.post(
        f"/api/v1/auth/login/{portal}", json={"email": email, "password": password}
    )
    assert response.status_code == 200
    return response.json()["access_token"]


def headers(token):
    return {"Authorization": f"Bearer {token}"}
