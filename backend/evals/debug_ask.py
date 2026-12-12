"""Shows what the model returned for one question.

Usage (from backend):  python -m evals.debug_ask ar "question text"
"""
import json
import sys

from evals import run as harness

lang, question = sys.argv[1], sys.argv[2]
gold_file = harness.configure_language(lang)
gold = json.loads(gold_file.read_text(encoding="utf-8-sig"))
harness.prepare_environment(False)
ctx = harness.setup(gold, "local")

from app.services.qa import answering  # noqa: E402
from app.services.retrieval.search import hybrid_search  # noqa: E402

for rank, hit in enumerate(hybrid_search(ctx.db, ctx.project, question, 5), start=1):
    print(f"hit {rank}: {hit.document.filename} p.{hit.chunk.page_number}")

original = answering.run_chat


def spy(*args, **kwargs):
    result = original(*args, **kwargs)
    print("RAW MODEL REPLY:", result.text)
    return result


answering.run_chat = spy
answer = answering.answer_question(ctx.db, ctx.project, ctx.admin, question, 5, None, "local")
print("found:", answer.found, "| answer:", answer.answer)
