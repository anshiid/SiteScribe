import httpx


class ApiError(Exception):
    """A readable problem from the SiteScribe API."""


class SiteScribeAPI:
    """A small client for the SiteScribe REST API. It logs in and renews its own token."""

    def __init__(self, base_url: str, email: str, password: str, portal: str, http: httpx.Client | None = None):
        self.http = http or httpx.Client(base_url=base_url, timeout=180)
        self._credentials = (portal, email, password)
        self._token: str | None = None

    def _login(self) -> None:
        portal, email, password = self._credentials
        response = self.http.post(
            f"/api/v1/auth/login/{portal}", json={"email": email, "password": password}
        )
        if response.status_code != 200:
            raise ApiError("Login failed. Check SITESCRIBE_EMAIL, SITESCRIBE_PASSWORD and SITESCRIBE_PORTAL.")
        self._token = response.json()["access_token"]

    def request(self, method: str, path: str, **kwargs):
        if self._token is None:
            self._login()
        for attempt in (1, 2):
            response = self.http.request(
                method, path, headers={"Authorization": f"Bearer {self._token}"}, **kwargs
            )
            if response.status_code == 401 and attempt == 1:
                self._login()  # the token expired: log in again once
                continue
            break
        if response.status_code >= 400:
            try:
                detail = response.json().get("detail")
            except ValueError:
                detail = response.text
            raise ApiError(f"{response.status_code}: {str(detail)[:200]}")
        return response.json() if response.content else None
