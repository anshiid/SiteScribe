"""Build a throwaway demo workspace in C:/dev/SiteScribe-demo (never touches data/).

Run from backend:  python -m scripts.seed_demo
Needs Ollama running. Takes a few minutes.
"""
import json
from datetime import date
from pathlib import Path

import evals.run as r

DEMO_DIR = Path("C:/dev/SiteScribe-demo")
PASSWORD = "Demo-Passw0rd-2026"
PREFER = "local"


def main() -> None:
    r.EVAL_DIR = DEMO_DIR
    gold = json.loads(r.configure_language("en").read_text(encoding="utf-8-sig"))
    r.prepare_environment(fresh=True)  # wipes C:/dev/SiteScribe-demo and points the app at it

    from sqlalchemy import select, update

    from app.core.security import hash_password
    from app.db import models
    from app.services.extraction.dependencies import run_dependency_extraction
    from app.services.extraction.risks import run_risk_extraction
    from app.services.extraction.tasks import run_extraction

    ctx = r.setup(gold, PREFER)
    db = ctx.db

    # Demo logins: admin, manager (added to the project) and one member
    admin = ctx.admin
    admin.email, admin.full_name = "demo-admin@example.com", "Demo Admin"
    admin.password_hash = hash_password(PASSWORD)
    member = db.scalar(select(models.User).where(models.User.full_name == "Sara Ali"))
    member.email = "demo-member@example.com"
    member.password_hash = hash_password(PASSWORD)
    manager = models.User(
        workspace_id=ctx.workspace.id,
        email="demo-manager@example.com",
        full_name="Demo Manager",
        password_hash=hash_password(PASSWORD),
        role=models.Role.MANAGER.value,
    )
    db.add(manager)
    db.flush()
    db.add(models.ProjectMember(project_id=ctx.project.id, user_id=manager.id))
    db.commit()

    for kind, runner in (("tasks", None), ("risks", run_risk_extraction), ("dependencies", run_dependency_extraction)):
        for item in gold["documents"]:
            document = ctx.docs[item["file"]]
            print(f"  extracting {kind} from {item['file']} ...")
            run = r.new_run(ctx, document, kind)
            if kind == "tasks":
                run_extraction(db, run.id, PREFER, date.fromisoformat(item["date"]))
            else:
                runner(db, run.id, PREFER)

    # Confirm everything except the newest document's items, so the review queue is not empty
    last_id = ctx.docs[gold["documents"][-1]["file"]].id
    for model in (models.Task, models.Risk, models.TaskDependency):
        db.execute(update(model).where(model.source == "ai", model.document_id != last_id).values(review_state="confirmed"))
        db.execute(update(model).where(model.source == "ai", model.document_id == last_id).values(review_state="suggested"))
    db.commit()

    print("\nDemo workspace ready in", DEMO_DIR)
    print(f"Logins (password for all: {PASSWORD})")
    print("  admin   demo-admin@example.com")
    print("  manager demo-manager@example.com")
    print("  member  demo-member@example.com")


if __name__ == "__main__":
    main()
