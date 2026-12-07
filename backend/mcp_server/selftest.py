"""Checks the MCP tools against a running SiteScribe API. Set the SITESCRIBE_* variables first."""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from mcp_server import tools  # noqa: E402
from mcp_server.client import SiteScribeAPI  # noqa: E402


def main() -> None:
    api = SiteScribeAPI(
        os.environ.get("SITESCRIBE_URL", "http://127.0.0.1:8000"),
        os.environ["SITESCRIBE_EMAIL"],
        os.environ["SITESCRIBE_PASSWORD"],
        os.environ.get("SITESCRIBE_PORTAL", "member"),
    )
    print(tools.list_projects(api))
    projects = api.request("GET", "/api/v1/projects")
    if projects:
        print()
        print(tools.get_project_health(api, projects[0]["id"]))


if __name__ == "__main__":
    main()
