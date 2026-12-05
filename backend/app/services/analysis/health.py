from collections import defaultdict, deque
from dataclasses import dataclass, field
from datetime import date, timedelta

SOON_DAYS = 7
UPCOMING_DAYS = 14
LIST_LIMIT = 10

# key: (label, points each, cap)
RULES = {
    "overdue": ("Overdue tasks", 8, 40),
    "blocked": ("Blocked tasks", 5, 15),
    "at_risk": ("Tasks at risk through dependencies", 3, 15),
    "conflict": ("Dependency date conflicts", 4, 12),
    "high_risk": ("Open high risks", 6, 24),
    "medium_risk": ("Open medium risks", 2, 10),
    "unowned_soon": ("Tasks due soon with no owner", 2, 8),
}
SEVERITY_ORDER = {"high": 0, "medium": 1, "low": 2}
ACTIVE_RISK_STATUSES = {"open", "mitigating"}


@dataclass
class TaskInfo:
    id: int
    title: str
    owner: str | None
    due_date: date | None
    status: str
    priority: str | None = None


@dataclass
class RiskInfo:
    id: int
    title: str
    severity: str
    status: str


@dataclass
class Signal:
    kind: str
    severity: str
    message: str
    task_ids: list[int] = field(default_factory=list)


@dataclass
class Deduction:
    reason: str
    count: int
    points: int


@dataclass
class Analysis:
    status: str
    score: int | None
    completion_pct: float
    task_counts: dict[str, int]
    risk_counts: dict[str, int]
    signals: list[Signal]
    deductions: list[Deduction]
    overdue: list[tuple[TaskInfo, int]]
    upcoming: list[TaskInfo]
    workload: list[tuple[str, int, int]]
    at_risk: dict[int, list[int]]


def compute_depths(task_ids: set[int], edges: list[tuple[int, int]]) -> dict[int, int]:
    """Layer of each task: 0 if it waits for nothing, else 1 + the deepest task it waits for."""
    predecessors: dict[int, list[int]] = defaultdict(list)
    for dependent_id, predecessor_id in edges:
        if dependent_id in task_ids and predecessor_id in task_ids:
            predecessors[dependent_id].append(predecessor_id)
    memo: dict[int, int] = {}

    def depth(node: int, trail: set[int]) -> int:
        if node in memo:
            return memo[node]
        if node in trail:  # loops are prevented elsewhere; never recurse forever
            return 0
        trail.add(node)
        value = 1 + max(depth(p, trail) for p in predecessors[node]) if predecessors[node] else 0
        trail.discard(node)
        memo[node] = value
        return value

    return {task_id: depth(task_id, set()) for task_id in task_ids}


def analyze(
    tasks: list[TaskInfo],
    edges: list[tuple[int, int]],
    risks: list[RiskInfo],
    today: date,
) -> Analysis:
    by_id = {task.id: task for task in tasks}
    open_tasks = [task for task in tasks if task.status != "done"]

    overdue = sorted(
        ((task, (today - task.due_date).days) for task in open_tasks if task.due_date and task.due_date < today),
        key=lambda pair: -pair[1],
    )
    blocked = [task for task in open_tasks if task.status == "blocked"]
    problem_ids = {task.id for task, _ in overdue} | {task.id for task in blocked}

    valid_edges = [(a, b) for a, b in edges if a in by_id and b in by_id]
    dependents: dict[int, list[int]] = defaultdict(list)
    for dependent_id, predecessor_id in valid_edges:
        dependents[predecessor_id].append(dependent_id)

    # A late or blocked task puts everything downstream of it at risk.
    at_risk: dict[int, set[int]] = {}
    for root in problem_ids:
        queue, seen = deque([root]), {root}
        while queue:
            current = queue.popleft()
            for dependent_id in dependents[current]:
                if dependent_id in seen:
                    continue
                seen.add(dependent_id)
                if dependent_id in problem_ids or by_id[dependent_id].status == "done":
                    continue
                at_risk.setdefault(dependent_id, set()).add(root)
                queue.append(dependent_id)

    conflicts = []
    for dependent_id, predecessor_id in valid_edges:
        waiting, predecessor = by_id[dependent_id], by_id[predecessor_id]
        if (
            waiting.status != "done"
            and predecessor.status != "done"
            and waiting.due_date
            and predecessor.due_date
            and predecessor.due_date > waiting.due_date
        ):
            conflicts.append((waiting, predecessor))

    soon_limit = today + timedelta(days=SOON_DAYS)
    unowned_soon = [
        task
        for task in open_tasks
        if task.owner is None and task.due_date and today <= task.due_date <= soon_limit
    ]
    undated = [task for task in open_tasks if task.due_date is None]
    active_risks = [risk for risk in risks if risk.status in ACTIVE_RISK_STATUSES]
    high_risks = [risk for risk in active_risks if risk.severity == "high"]
    medium_risks = [risk for risk in active_risks if risk.severity == "medium"]

    signals: list[Signal] = []
    for task, days in overdue:
        severity = "high" if days > 7 or task.priority == "high" else "medium"
        signals.append(Signal("overdue", severity, f"'{task.title}' is {days} day(s) overdue", [task.id]))
    for task in blocked:
        signals.append(Signal("blocked", "medium", f"'{task.title}' is blocked", [task.id]))
    for task_id, roots in at_risk.items():
        causes = ", ".join(f"'{by_id[root].title}'" for root in sorted(roots)[:2])
        signals.append(
            Signal("at_risk", "medium", f"'{by_id[task_id].title}' may slip because it depends on {causes}", [task_id, *sorted(roots)])
        )
    for waiting, predecessor in conflicts:
        signals.append(
            Signal(
                "dependency_conflict",
                "medium",
                f"'{waiting.title}' is due {waiting.due_date} but depends on '{predecessor.title}', due later ({predecessor.due_date})",
                [waiting.id, predecessor.id],
            )
        )
    for task in unowned_soon:
        signals.append(Signal("unowned_soon", "medium", f"'{task.title}' is due {task.due_date} and has no owner", [task.id]))
    for risk in high_risks:
        signals.append(Signal("high_risk", "high", f"High risk: {risk.title}"))
    if undated:
        signals.append(Signal("no_due_date", "low", f"{len(undated)} open task(s) have no due date", [t.id for t in undated]))
    signals.sort(key=lambda signal: SEVERITY_ORDER[signal.severity])

    counts = {
        "overdue": len(overdue),
        "blocked": len(blocked),
        "at_risk": len(at_risk),
        "conflict": len(conflicts),
        "high_risk": len(high_risks),
        "medium_risk": len(medium_risks),
        "unowned_soon": len(unowned_soon),
    }
    deductions = []
    for key, (label, each, cap) in RULES.items():
        if counts[key]:
            deductions.append(Deduction(label, counts[key], min(counts[key] * each, cap)))

    if not tasks and not risks:
        status, score = "no_data", None
    else:
        score = max(0, 100 - sum(d.points for d in deductions))
        status = "green" if score >= 75 else "amber" if score >= 50 else "red"

    done = sum(1 for task in tasks if task.status == "done")
    task_counts = {
        "total": len(tasks),
        "open": sum(1 for task in tasks if task.status == "open"),
        "in_progress": sum(1 for task in tasks if task.status == "in_progress"),
        "blocked": len(blocked),
        "done": done,
        "overdue": len(overdue),
    }
    risk_counts = {
        "active": len(active_risks),
        "high": len(high_risks),
        "medium": len(medium_risks),
        "low": sum(1 for risk in active_risks if risk.severity == "low"),
    }

    upcoming_limit = today + timedelta(days=UPCOMING_DAYS)
    upcoming = sorted(
        (task for task in open_tasks if task.due_date and today <= task.due_date <= upcoming_limit),
        key=lambda task: (task.due_date, task.id),
    )[:LIST_LIMIT]

    load: dict[str, list[int]] = {}
    overdue_ids = {task.id for task, _ in overdue}
    for task in open_tasks:
        entry = load.setdefault(task.owner or "Unassigned", [0, 0])
        entry[0] += 1
        entry[1] += 1 if task.id in overdue_ids else 0
    workload = sorted(
        ((owner, values[0], values[1]) for owner, values in load.items()),
        key=lambda row: (-row[2], -row[1], row[0]),
    )[:LIST_LIMIT]

    return Analysis(
        status=status,
        score=score,
        completion_pct=round(100 * done / len(tasks), 1) if tasks else 0.0,
        task_counts=task_counts,
        risk_counts=risk_counts,
        signals=signals,
        deductions=deductions,
        overdue=overdue[:LIST_LIMIT],
        upcoming=upcoming,
        workload=workload,
        at_risk={task_id: sorted(roots) for task_id, roots in at_risk.items()},
    )
