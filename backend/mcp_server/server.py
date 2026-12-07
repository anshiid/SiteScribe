"""SiteScribe MCP server (stdio). It is a thin client of the SiteScribe REST API.

Settings come from environment variables:
  SITESCRIBE_URL, SITESCRIBE_EMAIL, SITESCRIBE_PASSWORD, SITESCRIBE_PORTAL (default member),
  SITESCRIBE_ALLOW_WRITES (default false).
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from mcp.server.fastmcp import FastMCP  # noqa: E402

from mcp_server import tools  # noqa: E402
from mcp_server.client import ApiError, SiteScribeAPI  # noqa: E402

ALLOW_WRITES = os.environ.get("SITESCRIBE_ALLOW_WRITES", "false").lower() == "true"
_api: SiteScribeAPI | None = None


def api() -> SiteScribeAPI:
    global _api
    if _api is None:
        email = os.environ.get("SITESCRIBE_EMAIL")
        password = os.environ.get("SITESCRIBE_PASSWORD")
        if not email or not password:
            raise RuntimeError("Set SITESCRIBE_EMAIL and SITESCRIBE_PASSWORD.")
        _api = SiteScribeAPI(
            os.environ.get("SITESCRIBE_URL", "http://127.0.0.1:8000"),
            email,
            password,
            os.environ.get("SITESCRIBE_PORTAL", "member"),
        )
    return _api


def call(function, *args, **kwargs) -> str:
    try:
        return function(api(), *args, **kwargs)
    except ApiError as exc:
        return f"Error: {exc}"


mcp = FastMCP(
    "SiteScribe",
    instructions="Project intelligence for construction and engineering projects: documents, "
    "tasks, risks and health. Call list_projects first to get project ids.",
)


@mcp.tool()
def list_projects() -> str:
    """List the projects you can access, with their ids."""
    return call(tools.list_projects)


@mcp.tool()
def search_documents(project_id: int, query: str, top_k: int = 5) -> str:
    """Search a project's documents. Returns passages with file and page citations."""
    return call(tools.search_documents, project_id, query, top_k)


@mcp.tool()
def ask_project(project_id: int, question: str) -> str:
    """Ask a question about a project's documents. Returns a cited answer, or says it was not found."""
    return call(tools.ask_project, project_id, question)


@mcp.tool()
def list_tasks(project_id: int, status: str | None = None, overdue: bool = False,
               due_before: str | None = None) -> str:
    """List confirmed tasks. status is open, in_progress, done or blocked. due_before is YYYY-MM-DD."""
    return call(tools.list_tasks, project_id, status, overdue, due_before)


@mcp.tool()
def list_risks(project_id: int, severity: str | None = None, status: str | None = None) -> str:
    """List confirmed risks. severity is low, medium or high."""
    return call(tools.list_risks, project_id, severity, status)


@mcp.tool()
def get_project_health(project_id: int, as_of: str | None = None) -> str:
    """Project health score, delays and risks. as_of is an optional date, YYYY-MM-DD."""
    return call(tools.get_project_health, project_id, as_of)


if ALLOW_WRITES:

    @mcp.tool()
    def create_task(project_id: int, title: str, owner_user_id: int | None = None,
                    due_date: str | None = None, priority: str | None = None) -> str:
        """Create a task. Needs a manager or admin account."""
        return call(tools.create_task, project_id, title, owner_user_id, due_date, priority)

    @mcp.tool()
    def update_task(project_id: int, task_id: int, status: str | None = None,
                    due_date: str | None = None, priority: str | None = None) -> str:
        """Update a task's status, due date or priority."""
        return call(tools.update_task, project_id, task_id, status, due_date, priority)


if __name__ == "__main__":
    mcp.run()
