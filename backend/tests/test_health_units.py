from datetime import date

from app.services.analysis.health import RiskInfo, TaskInfo, analyze, compute_depths

TODAY = date(2026, 12, 10)


def task(task_id, title, due=None, status="open", owner="Ahmed", priority=None):
    return TaskInfo(task_id, title, owner, due, status, priority)


def kinds(result):
    return [signal.kind for signal in result.signals]


def test_no_tasks_means_no_data():
    result = analyze([], [], [], TODAY)
    assert result.status == "no_data"
    assert result.score is None
    assert result.completion_pct == 0.0


def test_healthy_project_scores_100():
    tasks = [task(1, "A", date(2026, 12, 30)), task(2, "B", date(2026, 12, 20))]
    result = analyze(tasks, [], [], TODAY)
    assert result.score == 100
    assert result.status == "green"
    assert result.signals == []


def test_overdue_task_costs_points_and_is_high_severity_after_a_week():
    result = analyze([task(1, "Permit", date(2026, 12, 1))], [], [], TODAY)
    assert result.score == 92
    assert result.signals[0].kind == "overdue"
    assert result.signals[0].severity == "high"
    assert result.overdue[0][1] == 9
    recent = analyze([task(1, "Permit", date(2026, 12, 8))], [], [], TODAY)
    assert recent.signals[0].severity == "medium"


def test_done_tasks_are_never_overdue():
    result = analyze([task(1, "Permit", date(2026, 12, 1), status="done")], [], [], TODAY)
    assert result.score == 100
    assert result.completion_pct == 100.0


def test_deductions_are_capped():
    tasks = [task(i, f"T{i}", date(2026, 12, 1)) for i in range(1, 11)]
    result = analyze(tasks, [], [], TODAY)
    assert result.deductions[0].count == 10
    assert result.deductions[0].points == 40
    assert result.score == 60
    assert result.status == "amber"


def test_delays_spread_to_dependent_tasks():
    tasks = [
        task(1, "Ceiling", date(2026, 12, 1)),
        task(2, "Electrical", date(2026, 12, 15)),
        task(3, "Lighting", date(2026, 12, 20)),
        task(4, "Handover", date(2026, 12, 25), status="done"),
    ]
    edges = [(2, 1), (3, 2), (4, 3)]
    result = analyze(tasks, edges, [], TODAY)
    assert set(result.at_risk) == {2, 3}
    assert result.at_risk[3] == [1]
    assert kinds(result).count("at_risk") == 2
    assert result.score == 100 - 8 - 6


def test_blocked_tasks_are_flagged_and_spread_delays():
    tasks = [task(1, "A", status="blocked"), task(2, "B", date(2026, 12, 30))]
    result = analyze(tasks, [(2, 1)], [], TODAY)
    assert "blocked" in kinds(result)
    assert set(result.at_risk) == {2}
    assert result.score == 100 - 5 - 3


def test_a_task_due_before_its_prerequisite_is_a_conflict():
    tasks = [task(1, "Ceiling", date(2026, 12, 20)), task(2, "Electrical", date(2026, 12, 15))]
    result = analyze(tasks, [(2, 1)], [], TODAY)
    assert "dependency_conflict" in kinds(result)
    assert result.score == 96


def test_active_risks_cost_points_and_closed_ones_do_not():
    risks = [
        RiskInfo(1, "Steel delay", "high", "open"),
        RiskInfo(2, "Weather", "medium", "mitigating"),
        RiskInfo(3, "Minor noise", "low", "open"),
        RiskInfo(4, "Old problem", "high", "resolved"),
    ]
    result = analyze([task(1, "A", date(2026, 12, 30))], [], risks, TODAY)
    assert result.risk_counts == {"active": 3, "high": 1, "medium": 1, "low": 1}
    assert kinds(result).count("high_risk") == 1
    assert result.score == 100 - 6 - 2


def test_tasks_due_soon_without_an_owner_are_flagged():
    result = analyze([task(1, "Order steel", date(2026, 12, 12), owner=None)], [], [], TODAY)
    assert "unowned_soon" in kinds(result)
    assert result.score == 98


def test_open_tasks_without_a_due_date_get_one_low_signal():
    result = analyze([task(1, "A"), task(2, "B")], [], [], TODAY)
    assert kinds(result) == ["no_due_date"]
    assert result.signals[0].severity == "low"
    assert result.score == 100


def test_workload_is_sorted_by_overdue_then_open_tasks():
    tasks = [
        task(1, "A", date(2026, 12, 1), owner="Ahmed"),
        task(2, "B", date(2026, 12, 30), owner="Ahmed"),
        task(3, "C", date(2026, 12, 30), owner="Sara"),
        task(4, "D", date(2026, 12, 30), owner=None),
    ]
    result = analyze(tasks, [], [], TODAY)
    assert result.workload[0] == ("Ahmed", 2, 1)
    assert {row[0] for row in result.workload} == {"Ahmed", "Sara", "Unassigned"}


def test_upcoming_lists_the_next_two_weeks_in_order():
    tasks = [
        task(1, "Later", date(2026, 12, 22)),
        task(2, "Soon", date(2026, 12, 11)),
        task(3, "Far", date(2027, 2, 1)),
    ]
    result = analyze(tasks, [], [], TODAY)
    assert [t.title for t in result.upcoming] == ["Soon", "Later"]


def test_layers_follow_the_longest_chain():
    layers = compute_depths({1, 2, 3, 4}, [(2, 1), (3, 2), (3, 1), (4, 3)])
    assert layers == {1: 0, 2: 1, 3: 2, 4: 3}
