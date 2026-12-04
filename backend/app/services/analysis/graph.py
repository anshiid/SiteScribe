from collections import defaultdict

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import TaskDependency


def active_edges(db: Session, project_id: int) -> list[tuple[int, int]]:
    """(task_id, depends_on_task_id) for every link that has not been rejected."""
    rows = db.execute(
        select(TaskDependency.task_id, TaskDependency.depends_on_task_id).where(
            TaskDependency.project_id == project_id, TaskDependency.review_state != "rejected"
        )
    ).all()
    return [(row.task_id, row.depends_on_task_id) for row in rows]


def would_create_cycle(edges: list[tuple[int, int]], task_id: int, depends_on_id: int) -> bool:
    """Would 'task depends on depends_on' close a loop? It does if depends_on already
    depends on task, directly or through other tasks."""
    if task_id == depends_on_id:
        return True
    graph: dict[int, list[int]] = defaultdict(list)
    for dependent, predecessor in edges:
        graph[dependent].append(predecessor)
    stack = [depends_on_id]
    seen: set[int] = set()
    while stack:
        node = stack.pop()
        if node == task_id:
            return True
        if node in seen:
            continue
        seen.add(node)
        stack.extend(graph[node])
    return False
