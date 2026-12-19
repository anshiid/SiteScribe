"""Fix the two existing tests that assumed a team member can see every task.

Usage:  python apply_test_fixes.py C:\\dev\\SiteScribe
"""
import sys
from pathlib import Path

PATCHES = {'backend/tests/test_dependencies.py': [('    review(client, setup, [link_id])\n'
                                         '    assert len(links(client, setup, token=member)) == 1\n',
                                         '    review(client, setup, [link_id])\n'
                                         '    # confirmed, but the member owns neither task, so the link '
                                         'stays hidden from them\n'
                                         '    assert links(client, setup, token=member) == []\n'
                                         '\n'
                                         '    members = '
                                         'client.get(f"/api/v1/projects/{setup.project_id}/members", '
                                         'headers=headers(setup.token)).json()\n'
                                         '    ahmed = next(m["id"] for m in members if m["email"] == '
                                         '"ahmed@example.com")\n'
                                         '    for task_id in (setup.electrical, setup.ceiling):\n'
                                         '        client.patch(\n'
                                         '            '
                                         'f"/api/v1/projects/{setup.project_id}/tasks/{task_id}",\n'
                                         '            json={"owner_user_id": ahmed},\n'
                                         '            headers=headers(setup.token),\n'
                                         '        )\n'
                                         '    assert len(links(client, setup, token=member)) == 1\n')],
 'backend/tests/test_mcp.py': [('    client.post(f"{base}/tasks", json={"title": "Late job", "due_date": '
                                '"2020-01-01"}, headers=headers(setup.token))\n',
                                '    members = client.get(f"{base}/members", '
                                'headers=headers(setup.token)).json()\n'
                                '    ahmed = next(m["id"] for m in members if m["email"] == '
                                '"ahmed@example.com")\n'
                                '    client.post(\n'
                                '        f"{base}/tasks",\n'
                                '        json={"title": "Late job", "due_date": "2020-01-01", '
                                '"owner_user_id": ahmed},\n'
                                '        headers=headers(setup.token),\n'
                                '    )\n'
                                '    client.post(\n'
                                '        f"{base}/tasks",\n'
                                '        json={"title": "Unassigned foundation work", "due_date": '
                                '"2020-01-01"},\n'
                                '        headers=headers(setup.token),\n'
                                '    )\n'),
                               ('    assert "Late job" in tools.list_tasks(api, setup.project_id, '
                                'overdue=True)\n',
                                '    assert "Late job" in tools.list_tasks(api, setup.project_id, '
                                'overdue=True)\n'
                                '    assert "Unassigned foundation work" not in tools.list_tasks(api, '
                                'setup.project_id, overdue=True)\n')]}

MARKERS = {'backend/tests/test_dependencies.py': 'the member owns neither task',
 'backend/tests/test_mcp.py': 'Unassigned foundation work'}


def apply(root: Path) -> bool:
    ok = True
    for relative, edits in PATCHES.items():
        path = root / relative
        if not path.exists():
            print(f"MISSING  {relative}")
            ok = False
            continue
        raw = path.read_bytes().decode("utf-8")
        crlf = "\r\n" in raw
        text = raw.replace("\r\n", "\n")
        if MARKERS[relative] in text:
            print(f"already patched  {relative}")
            continue
        for old, new in edits:
            if text.count(old) != 1:
                print(f"NOT PATCHED  {relative}: expected one match, found {text.count(old)} for: {old.splitlines()[0].strip()[:70]}")
                ok = False
                break
            text = text.replace(old, new)
        else:
            path.write_bytes((text.replace("\n", "\r\n") if crlf else text).encode("utf-8"))
            print(f"patched  {relative}")
    return ok


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    sys.exit(0 if apply(Path(sys.argv[1])) else 1)
