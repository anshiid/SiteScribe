from datetime import date

from app.db.models import Project, Task
from app.services.agent.tools import ToolContext, run_read_tool


def make_context(db_session, make_user):
    user = make_user("boss@example.com", "manager")
    project = Project(workspace_id=user.workspace_id, name="Tower", created_by=user.id)
    db_session.add(project)
    db_session.flush()

    def add(title, owner, status="in_progress", state="confirmed"):
        db_session.add(
            Task(
                workspace_id=user.workspace_id,
                project_id=project.id,
                title=title,
                owner_name=owner,
                due_date=date(2026, 11, 25),
                status=status,
                review_state=state,
                source="manual",
                created_by=user.id,
            )
        )

    add("Install edge protection on the east scaffolding", "Omar")
    add("Submit the corrected scaffold certificate", "Sara", status="open")
    add("Install edge cables on the west side", "Omar", state="suggested")
    db_session.commit()
    return ToolContext(db=db_session, user=user, project=project)


def test_query_finds_in_progress_task(db_session, make_user):
    ctx = make_context(db_session, make_user)
    out = run_read_tool(ctx, "list_tasks", {"query": "who will install edge protection"})
    assert "Install edge protection on the east scaffolding" in out
    assert "owner: Omar" in out
    assert "edge cables" not in out


def test_task_text_in_owner_field_is_treated_as_keywords(db_session, make_user):
    ctx = make_context(db_session, make_user)
    out = run_read_tool(ctx, "list_tasks", {"owner": "install edge protection"})
    assert "Install edge protection on the east scaffolding" in out


def test_real_owner_filter_still_works(db_session, make_user):
    ctx = make_context(db_session, make_user)
    omar = run_read_tool(ctx, "list_tasks", {"owner": "omar"})
    assert "edge protection" in omar and "certificate" not in omar
    sara = run_read_tool(ctx, "list_tasks", {"owner": "sara"})
    assert "certificate" in sara and "edge protection" not in sara


def test_empty_result_points_to_document_search(db_session, make_user):
    ctx = make_context(db_session, make_user)
    out = run_read_tool(ctx, "list_tasks", {"query": "concrete pour"})
    assert "No tasks found" in out and "search_documents" in out
