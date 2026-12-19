"""Apply the "members see only their own tasks" change to the SiteScribe source tree.

Usage (from any folder, with the project's Python):  python apply_member_visibility.py C:\\dev\\SiteScribe
Each edit is checked against the exact code it replaces. A file that is already patched is skipped,
and a file whose code differs from what was expected is left untouched and reported.
"""
import sys
from pathlib import Path

PATCHES = {'backend/app/api/v1/dependencies.py': [('        # Members never see unreviewed AI output, or links to '
                                         'tasks they cannot see.\n'
                                         '        query = query.where(\n'
                                         '            TaskDependency.review_state == "confirmed",\n'
                                         '            Dependent.review_state == "confirmed",\n'
                                         '            Predecessor.review_state == "confirmed",\n'
                                         '        )',
                                         '        # Members never see unreviewed AI output, or links to '
                                         'tasks they cannot see:\n'
                                         '        # they see only links between tasks assigned to them.\n'
                                         '        query = query.where(\n'
                                         '            TaskDependency.review_state == "confirmed",\n'
                                         '            Dependent.review_state == "confirmed",\n'
                                         '            Predecessor.review_state == "confirmed",\n'
                                         '            Dependent.owner_user_id == user.id,\n'
                                         '            Predecessor.owner_user_id == user.id,\n'
                                         '        )')],
 'backend/app/api/v1/digest.py': [('        tasks, infos, links, risks = _load(db, project)\n',
                                   '        tasks, infos, links, risks = _load(db, project, user)\n')],
 'backend/app/api/v1/health.py': [('from app.db.models import Project, Risk, Task, TaskDependency',
                                   'from app.db.models import Project, Risk, Role, Task, TaskDependency'),
                                  ('def _load(db, project: Project):\n'
                                   '    """Only confirmed data counts: unreviewed AI output never changes a '
                                   'score."""\n'
                                   '    tasks = db.scalars(\n'
                                   '        select(Task).where(Task.project_id == project.id, '
                                   'Task.review_state == "confirmed")\n'
                                   '    ).all()',
                                   'def _load(db, project: Project, user=None):\n'
                                   '    """Only confirmed data counts: unreviewed AI output never changes a '
                                   'score.\n'
                                   '\n'
                                   '    A team member sees only the tasks assigned to them, so for a member '
                                   'the analysis covers just those.\n'
                                   '    """\n'
                                   '    query = select(Task).where(Task.project_id == project.id, '
                                   'Task.review_state == "confirmed")\n'
                                   '    if user is not None and user.role == Role.MEMBER.value:\n'
                                   '        query = query.where(Task.owner_user_id == user.id)\n'
                                   '    tasks = db.scalars(query).all()'),
                                  ('    _, infos, links, risks = _load(db, project)\n',
                                   '    _, infos, links, risks = _load(db, project, user)\n'),
                                  ('    tasks, infos, links, risks = _load(db, project)\n',
                                   '    tasks, infos, links, risks = _load(db, project, user)\n')],
 'backend/app/api/v1/tasks.py': [('    if user.role == Role.MEMBER.value:\n'
                                  '        query = query.where(Task.review_state == "confirmed")  # members '
                                  'never see unreviewed AI output\n'
                                  '    elif review_state:',
                                  '    if user.role == Role.MEMBER.value:\n'
                                  '        # members never see unreviewed AI output, and only the tasks '
                                  'assigned to them\n'
                                  '        query = query.where(Task.review_state == "confirmed", '
                                  'Task.owner_user_id == user.id)\n'
                                  '    elif review_state:'),
                                 ('    if user.role == Role.MEMBER.value and task.review_state != '
                                  '"confirmed":\n'
                                  '        raise HTTPException(404, "Task not found")',
                                  '    if user.role == Role.MEMBER.value and (task.review_state != '
                                  '"confirmed" or task.owner_user_id != user.id):\n'
                                  '        raise HTTPException(404, "Task not found")')],
 'backend/app/services/agent/tools.py': [('    confirmed = (Task.project_id == ctx.project.id, '
                                          'Task.review_state == "confirmed")\n'
                                          '    stmt = select(Task).where(*confirmed)',
                                          '    confirmed = (Task.project_id == ctx.project.id, '
                                          'Task.review_state == "confirmed")\n'
                                          '    if not _is_manager(ctx.user):  # team members see only the '
                                          'tasks assigned to them\n'
                                          '        confirmed = (*confirmed, Task.owner_user_id == '
                                          'ctx.user.id)\n'
                                          '    stmt = select(Task).where(*confirmed)'),
                                         ('    _, infos, links, risks = _load(ctx.db, ctx.project)\n',
                                          '    _, infos, links, risks = _load(ctx.db, ctx.project, '
                                          'ctx.user)\n')],
 'frontend/src/pages/ProjectPage.tsx': [('      <div className="project-bar">\n',
                                         '      {!isManager ? (\n'
                                         '        <p className="muted" style={{ marginBottom: "0.75rem" }}>\n'
                                         '          You see the tasks assigned to you.\n'
                                         '        </p>\n'
                                         '      ) : null}\n'
                                         '      <div className="project-bar">\n')]}

MARKERS = {'backend/app/api/v1/dependencies.py': 'Dependent.owner_user_id == user.id',
 'backend/app/api/v1/digest.py': '_load(db, project, user)',
 'backend/app/api/v1/health.py': 'user=None',
 'backend/app/api/v1/tasks.py': 'and only the tasks assigned to them',
 'backend/app/services/agent/tools.py': '# team members see only the tasks assigned to them',
 'frontend/src/pages/ProjectPage.tsx': 'You see the tasks assigned to you.'}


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
