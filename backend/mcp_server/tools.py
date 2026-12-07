"""The SiteScribe tools. Each function takes a SiteScribeAPI and returns plain text."""


def list_projects(api) -> str:
    projects = api.request("GET", "/api/v1/projects")
    if not projects:
        return "No projects."
    return "\n".join(f"#{p['id']} {p['name']} ({p['status']})" for p in projects)


def search_documents(api, project_id: int, query: str, top_k: int = 5) -> str:
    body = {"query": query, "top_k": max(1, min(int(top_k), 10))}
    hits = api.request("POST", f"/api/v1/projects/{project_id}/search", json=body)
    if not hits:
        return "No matching passages."
    return "\n\n".join(f"[{h['citation']}] {h['text'][:500]}" for h in hits)


def ask_project(api, project_id: int, question: str) -> str:
    result = api.request("POST", f"/api/v1/projects/{project_id}/ask", json={"question": question})
    if not result["found"]:
        return result["answer"]
    sources = "\n".join(f"[{c['marker']}] {c['citation']}" for c in result["citations"])
    return f"{result['answer']}\n\nSources:\n{sources}"


def list_tasks(api, project_id: int, status: str | None = None, overdue: bool = False,
               due_before: str | None = None) -> str:
    params = {}
    if status:
        params["status"] = status
    if overdue:
        params["overdue"] = "true"
    if due_before:
        params["due_before"] = due_before
    tasks = api.request("GET", f"/api/v1/projects/{project_id}/tasks", params=params)
    if not tasks:
        return "No matching tasks."
    lines = [f"{len(tasks)} task(s):"]
    lines += [
        f"#{t['id']} {t['title']} | owner: {t['owner_name'] or 'none'} | due: {t['due_date'] or 'none'} | "
        f"{t['status']} | priority: {t['priority'] or 'none'}"
        for t in tasks
    ]
    return "\n".join(lines)


def list_risks(api, project_id: int, severity: str | None = None, status: str | None = None) -> str:
    params = {k: v for k, v in (("severity", severity), ("status", status)) if v}
    risks = api.request("GET", f"/api/v1/projects/{project_id}/risks", params=params)
    if not risks:
        return "No matching risks."
    return "\n".join(f"#{r['id']} [{r['severity']}/{r['category']}/{r['status']}] {r['title']}" for r in risks)


def get_project_health(api, project_id: int, as_of: str | None = None) -> str:
    health = api.request(
        "GET", f"/api/v1/projects/{project_id}/health", params={"as_of": as_of} if as_of else None
    )
    if health["status"] == "no_data":
        return "No confirmed project data yet."
    lines = [
        f"Health: {health['status']} ({health['score']}/100) as of {health['as_of']}.",
        f"Tasks: {health['task_counts']}",
        f"Risks: {health['risk_counts']}",
    ]
    lines += [f"- ({s['severity']}) {s['message']}" for s in health["signals"][:8]]
    return "\n".join(lines)


def create_task(api, project_id: int, title: str, owner_user_id: int | None = None,
                due_date: str | None = None, priority: str | None = None) -> str:
    body = {"title": title}
    if owner_user_id:
        body["owner_user_id"] = owner_user_id
    if due_date:
        body["due_date"] = due_date
    if priority:
        body["priority"] = priority
    task = api.request("POST", f"/api/v1/projects/{project_id}/tasks", json=body)
    return f"Created task #{task['id']} '{task['title']}'."


def update_task(api, project_id: int, task_id: int, status: str | None = None,
                due_date: str | None = None, priority: str | None = None) -> str:
    body = {k: v for k, v in (("status", status), ("due_date", due_date), ("priority", priority)) if v}
    if not body:
        return "Nothing to change: give status, due_date or priority."
    task = api.request("PATCH", f"/api/v1/projects/{project_id}/tasks/{task_id}", json=body)
    return f"Updated task #{task['id']} '{task['title']}' (status: {task['status']})."
