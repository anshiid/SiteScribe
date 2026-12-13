"""SiteScribe evaluation harness. Run from the backend folder:

    python -m evals.make_sample_data
    python -m evals.run --suite all --provider local

It uses its own database under data/eval, so your real project data is never touched.
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import time
import uuid
from datetime import date, datetime
from difflib import SequenceMatcher
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
SAMPLES = HERE / "samples"
RESULTS = HERE / "results"
EVAL_DIR = HERE.parent.parent / "data" / "eval"
SUITES = ["search", "ask", "tasks", "risks", "dependencies"]


LANG = "en"


def configure_language(lang: str) -> Path:
    """Point the harness at the Arabic samples, answer key and database when lang is ar."""
    global LANG, SAMPLES, EVAL_DIR
    LANG = lang
    if lang == "ar":
        SAMPLES = HERE / "samples_ar"
        EVAL_DIR = HERE.parent.parent / "data" / "eval-ar"
        return HERE / "gold_ar.json"
    return HERE / "gold.json"


def norm(text: str) -> str:
    from app.services.arabic import fold_arabic
    return " ".join(re.findall(r"\w+", fold_arabic((text or "").lower())))


def similarity(a: str, b: str) -> float:
    a, b = norm(a), norm(b)
    if not a or not b:
        return 0.0
    ratio = SequenceMatcher(None, a, b).ratio()
    words_a, words_b = set(a.split()), set(b.split())
    return max(ratio, len(words_a & words_b) / len(words_a | words_b))


def match(predicted, gold, key_predicted, key_gold, threshold=0.6):
    """Greedy one-to-one matching by similarity. Returns (predicted index, gold index, score)."""
    scored = sorted(
        (
            (similarity(key_predicted(p), key_gold(g)), i, j)
            for i, p in enumerate(predicted)
            for j, g in enumerate(gold)
        ),
        reverse=True,
    )
    used_predicted, used_gold, pairs = set(), set(), []
    for score, i, j in scored:
        if score < threshold:
            break
        if i in used_predicted or j in used_gold:
            continue
        used_predicted.add(i)
        used_gold.add(j)
        pairs.append((i, j, score))
    return pairs


def prf(matched: int, predicted: int, gold: int) -> dict:
    precision = matched / predicted if predicted else 0.0
    recall = matched / gold if gold else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {
        "matched": matched,
        "predicted": predicted,
        "gold": gold,
        "precision": round(precision, 3),
        "recall": round(recall, 3),
        "f1": round(f1, 3),
    }


def ratio(part: int, whole: int) -> float:
    return round(part / whole, 3) if whole else None


def first_name(name: str | None) -> str:
    words = norm(name or "").split()
    return words[0] if words else ""


def resolve_title(title: str, gold_titles: list[str]) -> str | None:
    """The answer-key task a predicted task title refers to, or None if it matches none."""
    best = max(gold_titles, key=lambda g: similarity(title, g))
    return best if similarity(title, best) >= 0.5 else None


def prepare_environment(fresh: bool) -> None:
    if fresh and EVAL_DIR.exists():
        shutil.rmtree(EVAL_DIR)
    EVAL_DIR.mkdir(parents=True, exist_ok=True)
    os.environ["DATABASE_URL"] = f"sqlite:///{(EVAL_DIR / 'eval.db').as_posix()}"
    os.environ["UPLOAD_DIR"] = str(EVAL_DIR / "uploads")
    os.environ["INDEX_DIR"] = str(EVAL_DIR / "indexes")
    os.environ["RATE_LIMIT_ENABLED"] = "false"


def setup(gold: dict, prefer: str) -> SimpleNamespace:
    from sqlalchemy import select

    from app.core.config import settings
    from app.core.security import hash_password
    from app.db import models
    from app.db.base import Base
    from app.db.session import SessionLocal, engine
    from app.services.ingestion.pipeline import process_document
    from app.services.ingestion.storage import ALLOWED_TYPES, upload_root

    Base.metadata.create_all(engine)
    db = SessionLocal()
    workspace = db.scalar(select(models.Workspace))
    if workspace is None:
        workspace = models.Workspace(name="Evaluation workspace")
        db.add(workspace)
        db.flush()
        admin = models.User(
            workspace_id=workspace.id,
            email="eval-admin@example.com",
            full_name="Eval Admin",
            password_hash=hash_password("unused-evaluation-password"),
            role="admin",
        )
        db.add(admin)
        db.flush()
        project = models.Project(workspace_id=workspace.id, name=gold["project"]["name"], created_by=admin.id)
        db.add(project)
        db.flush()
        for name in gold["project"]["members"]:
            member = models.User(
                workspace_id=workspace.id,
                email=f"user-{hashlib.md5(name.encode('utf-8')).hexdigest()[:8]}@example.com",
                full_name=name,
                password_hash=hash_password("unused-evaluation-password"),
                role="member",
            )
            db.add(member)
            db.flush()
            db.add(models.ProjectMember(project_id=project.id, user_id=member.id))
        db.commit()
    admin = db.scalar(select(models.User).where(models.User.role == "admin"))
    project = db.scalar(select(models.Project))

    if prefer == "external":
        if not settings.ifm_api_key:
            raise SystemExit("IFM_API_KEY is not set in the .env file.")
        workspace.allow_external_llm = True
        db.commit()

    existing = {d.filename: d for d in db.scalars(select(models.Document))}
    for item in gold["documents"]:
        document = existing.get(item["file"])
        if document is None:
            path = SAMPLES / item["file"]
            data = path.read_bytes()
            relative = Path(str(workspace.id)) / str(project.id) / f"{uuid.uuid4().hex}{path.suffix.lower()}"
            target = upload_root() / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
            document = models.Document(
                workspace_id=workspace.id,
                project_id=project.id,
                uploaded_by=admin.id,
                filename=path.name,
                stored_path=relative.as_posix(),
                file_type=ALLOWED_TYPES[path.suffix.lower()],
                doc_type=item["doc_type"],
                size_bytes=len(data),
                sha256=hashlib.sha256(data).hexdigest(),
            )
            db.add(document)
            db.commit()
        if document.status != "ready":
            print(f"  ingesting {document.filename} ...")
            process_document(db, document.id)
            db.refresh(document)
        if document.status != "ready":
            raise SystemExit(f"Could not ingest {document.filename}: {document.error}")
        existing[item["file"]] = document
    return SimpleNamespace(db=db, workspace=workspace, project=project, admin=admin, docs=existing, gold=gold)


def suite_search(ctx, prefer):
    from app.services.retrieval.search import hybrid_search

    rows = []
    questions = [q for q in ctx.gold["questions"] if q["source"]]
    for number, item in enumerate(questions, start=1):
        started = time.perf_counter()
        hits = hybrid_search(ctx.db, ctx.project, item["question"], 5)
        elapsed = int((time.perf_counter() - started) * 1000)
        rank = next((i for i, hit in enumerate(hits, start=1) if hit.document.filename == item["source"]), None)
        rows.append({"question": item["question"], "rank": rank, "ms": elapsed})
        print(f"  [{number}/{len(questions)}] rank={rank} {item['question']}")
    total = len(rows)
    return {
        "questions": total,
        "hit@1": ratio(sum(1 for r in rows if r["rank"] == 1), total),
        "hit@3": ratio(sum(1 for r in rows if r["rank"] and r["rank"] <= 3), total),
        "hit@5": ratio(sum(1 for r in rows if r["rank"]), total),
        "mrr": round(sum(1 / r["rank"] for r in rows if r["rank"]) / total, 3) if total else 0.0,
        "avg_ms": round(sum(r["ms"] for r in rows) / total) if total else 0,
        "details": rows,
    }


def suite_ask(ctx, prefer):
    from app.llm.router import AllProvidersFailed
    from app.services.qa.answering import answer_question

    rows = []
    for number, item in enumerate(ctx.gold["questions"], start=1):
        started = time.perf_counter()
        try:
            answer = answer_question(ctx.db, ctx.project, ctx.admin, item["question"], 5, None, prefer)
        except AllProvidersFailed as exc:
            rows.append({"question": item["question"], "error": str(exc)[:200]})
            print(f"  [{number}] ERROR {exc}")
            continue
        elapsed = int((time.perf_counter() - started) * 1000)
        row = {"question": item["question"], "answerable": bool(item["source"]), "found": answer.found,
               "answer": answer.answer, "ms": elapsed}
        if item["source"]:
            text = norm(answer.answer)
            row["correct"] = answer.found and any(norm(s) in text for s in item["answer_contains"])
            files = [c.hit.document.filename for c in answer.citations]
            row["cited_ok"] = item["source"] in files
            if item.get("source_page"):
                row["page_ok"] = any(
                    c.hit.document.filename == item["source"] and c.hit.chunk.page_number == item["source_page"]
                    for c in answer.citations
                )
        else:
            row["refused"] = not answer.found
        rows.append(row)
        print(f"  [{number}/{len(ctx.gold['questions'])}] {elapsed} ms found={answer.found} {item['question']}")

    answerable = [r for r in rows if r.get("answerable") is True]
    correct = [r for r in answerable if r.get("correct")]
    unanswerable = [r for r in rows if r.get("answerable") is False]
    paged = [r for r in answerable if "page_ok" in r]
    return {
        "answerable_questions": len(answerable),
        "answer_accuracy": ratio(len(correct), len(answerable)),
        "citation_accuracy": ratio(sum(1 for r in correct if r["cited_ok"]), len(correct)),
        "page_accuracy": ratio(sum(1 for r in paged if r["page_ok"]), len(paged)),
        "unanswerable_questions": len(unanswerable),
        "correct_refusal_rate": ratio(sum(1 for r in unanswerable if r["refused"]), len(unanswerable)),
        "errors": sum(1 for r in rows if "error" in r),
        "avg_ms": round(sum(r["ms"] for r in rows if "ms" in r) / max(1, sum(1 for r in rows if "ms" in r))),
        "details": rows,
    }


def new_run(ctx, document, kind):
    from app.db import models

    run = models.ExtractionRun(
        workspace_id=ctx.workspace.id,
        project_id=ctx.project.id,
        document_id=document.id,
        requested_by=ctx.admin.id,
        kind=kind,
    )
    ctx.db.add(run)
    ctx.db.commit()
    return run


def suite_tasks(ctx, prefer):
    from sqlalchemy import select

    from app.db import models
    from app.services.extraction.tasks import run_extraction

    matched = predicted_total = gold_total = owner_ok = due_ok = 0
    details = []
    for item in ctx.gold["documents"]:
        document = ctx.docs[item["file"]]
        print(f"  extracting tasks from {item['file']} ...")
        run = new_run(ctx, document, "tasks")
        run_extraction(ctx.db, run.id, prefer, date.fromisoformat(item["date"]))
        ctx.db.refresh(run)
        predicted = list(ctx.db.scalars(
            select(models.Task).where(models.Task.document_id == document.id, models.Task.source == "ai")
        ))
        gold = [t for t in ctx.gold["tasks"] if t["document"] == item["file"]]
        pairs = match(predicted, gold, lambda t: t.title, lambda g: g["title"])
        for i, j, _ in pairs:
            owner_ok += first_name(predicted[i].owner_name) == first_name(gold[j]["owner"])
            due_ok += bool(predicted[i].due_date and predicted[i].due_date.isoformat() == gold[j]["due"])
        matched += len(pairs)
        predicted_total += len(predicted)
        gold_total += len(gold)
        details.append({
            "document": item["file"], "run_status": run.status, "dropped": run.dropped,
            "chunks_failed": run.chunks_failed,
            "missed": [g["title"] for j, g in enumerate(gold) if j not in {p[1] for p in pairs}],
            "extra": [p.title for i, p in enumerate(predicted) if i not in {p[0] for p in pairs}],
        })
    result = prf(matched, predicted_total, gold_total)
    result["owner_accuracy"] = ratio(owner_ok, matched)
    result["due_date_accuracy"] = ratio(due_ok, matched)
    result["details"] = details
    return result


def suite_risks(ctx, prefer):
    from sqlalchemy import select

    from app.db import models
    from app.services.extraction.risks import run_risk_extraction

    matched = predicted_total = gold_total = category_ok = severity_ok = severity_total = 0
    details = []
    for item in ctx.gold["documents"]:
        document = ctx.docs[item["file"]]
        print(f"  extracting risks from {item['file']} ...")
        run = new_run(ctx, document, "risks")
        run_risk_extraction(ctx.db, run.id, prefer)
        ctx.db.refresh(run)
        predicted = list(ctx.db.scalars(
            select(models.Risk).where(models.Risk.document_id == document.id, models.Risk.source == "ai")
        ))
        gold = [r for r in ctx.gold["risks"] if r["document"] == item["file"]]
        found, extra = set(), []
        for risk in predicted:
            quote = norm(risk.source_quote)
            index = next((j for j, g in enumerate(gold) if j not in found and norm(g["evidence"]) in quote), None)
            if index is None:
                extra.append(risk.title)
                continue
            found.add(index)
            category_ok += risk.category == gold[index]["category"]
            if gold[index]["severity"]:
                severity_total += 1
                severity_ok += risk.severity == gold[index]["severity"]
        matched += len(found)
        predicted_total += len(predicted)
        gold_total += len(gold)
        details.append({
            "document": item["file"], "run_status": run.status, "dropped": run.dropped,
            "missed": [g["title"] for j, g in enumerate(gold) if j not in found], "extra": extra,
        })
    result = prf(matched, predicted_total, gold_total)
    result["category_accuracy"] = ratio(category_ok, matched)
    result["severity_accuracy"] = ratio(severity_ok, severity_total)
    result["details"] = details
    return result


def suite_dependencies(ctx, prefer):
    from sqlalchemy import select

    from app.db import models
    from app.services.extraction.dependencies import run_dependency_extraction

    if not ctx.db.scalar(select(models.Task.id)):
        raise SystemExit("There are no tasks yet. Run the tasks suite first (or use --suite all).")
    matched = predicted_total = gold_total = 0
    details = []
    for item in ctx.gold["documents"]:
        document = ctx.docs[item["file"]]
        print(f"  extracting dependencies from {item['file']} ...")
        run = new_run(ctx, document, "dependencies")
        run_dependency_extraction(ctx.db, run.id, prefer)
        ctx.db.refresh(run)
        links = list(ctx.db.scalars(
            select(models.TaskDependency).where(
                models.TaskDependency.document_id == document.id, models.TaskDependency.source == "ai"
            )
        ))
        predicted = [
            (ctx.db.get(models.Task, link.task_id).title, ctx.db.get(models.Task, link.depends_on_task_id).title)
            for link in links
        ]
        gold = [d for d in ctx.gold["dependencies"] if d["document"] == item["file"]]
        gold_titles = [t["title"] for t in ctx.gold["tasks"]]
        found = set()
        for task_title, predecessor_title in predicted:
            pair = (resolve_title(task_title, gold_titles), resolve_title(predecessor_title, gold_titles))
            index = next((j for j, g in enumerate(gold) if j not in found and pair == (g["task"], g["depends_on"])), None)
            if index is not None:
                found.add(index)
        matched += len(found)
        predicted_total += len(predicted)
        gold_total += len(gold)
        details.append({
            "document": item["file"], "run_status": run.status, "predicted": predicted,
            "missed": [g["task"] for j, g in enumerate(gold) if j not in found],
        })
    result = prf(matched, predicted_total, gold_total)
    result["details"] = details
    return result


def write_report(results: dict, prefer: str, models_used: list[str]) -> Path:
    RESULTS.mkdir(exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    base = RESULTS / f"{stamp}-{prefer}{'' if LANG == 'en' else '-' + LANG}"
    base.with_suffix(".json").write_text(json.dumps(results, indent=2, default=str), encoding="utf-8")
    lines = [
        f"# SiteScribe evaluation - {datetime.now():%Y-%m-%d %H:%M}",
        "",
        f"Provider mode: {prefer}. Models used: {', '.join(models_used) or 'none'}.",
        "",
        "| Suite | Metric | Value |",
        "|---|---|---|",
    ]
    for suite, metrics in results.items():
        for key, value in metrics.items():
            if key != "details":
                lines.append(f"| {suite} | {key} | {'n/a' if value is None else value} |")
    base.with_suffix(".md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return base.with_suffix(".md")


def main() -> None:
    parser = argparse.ArgumentParser(description="SiteScribe evaluation harness")
    parser.add_argument("--suite", default="all", choices=[*SUITES, "all"])
    parser.add_argument("--provider", default="local", choices=["local", "external", "auto"])
    parser.add_argument("--fresh", action="store_true", help="delete the evaluation database first")
    parser.add_argument("--lang", default="en", choices=["en", "ar"], help="evaluate the English or the Arabic set")
    args = parser.parse_args()

    gold_file = configure_language(args.lang)
    gold = json.loads(gold_file.read_text(encoding="utf-8-sig"))
    missing = [d["file"] for d in gold["documents"] if not (SAMPLES / d["file"]).exists()]
    if missing:
        raise SystemExit(f"Sample files are missing. Run: python -m evals.make_sample_data{'_ar' if args.lang == 'ar' else ''}")

    prepare_environment(args.fresh)
    print("Preparing the evaluation project ...")
    ctx = setup(gold, args.provider)

    runners = {"search": suite_search, "ask": suite_ask, "tasks": suite_tasks,
               "risks": suite_risks, "dependencies": suite_dependencies}
    chosen = SUITES if args.suite == "all" else [args.suite]
    results = {}
    for name in chosen:
        print(f"\n== {name} ==")
        results[name] = runners[name](ctx, args.provider)

    from sqlalchemy import select

    from app.core.config import settings
    from app.db import models

    used = sorted({f"{p}/{m}" for p, m in ctx.db.execute(
        select(models.LLMUsageLog.provider, models.LLMUsageLog.model).distinct())})
    used.append(f"embeddings/{settings.embedding_model}")
    path = write_report(results, args.provider, used)

    print("\n== Summary ==")
    for suite, metrics in results.items():
        print(suite, {k: v for k, v in metrics.items() if k != "details"})
    print(f"\nReport saved to {path}")


if __name__ == "__main__":
    main()

