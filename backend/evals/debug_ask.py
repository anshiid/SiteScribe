"""Shows what the model returned for one answer-key question.

Usage (from backend):  python -m evals.debug_ask ar 3
"""
import json
import sys

from evals import run as harness

lang, number = sys.argv[1], int(sys.argv[2])
gold_file = harness.configure_language(lang)
gold = json.loads(gold_file.read_text(encoding="utf-8-sig"))
question = gold["questions"][number - 1]["question"]
print("QUESTION:", ascii(question))
harness.prepare_environment(False)
ctx = harness.setup(gold, "local")

from app.services.qa import answering  # noqa: E402
from app.services.retrieval.search import hybrid_search  # noqa: E402

expected = gold["questions"][number - 1]["answer_contains"]
for rank, hit in enumerate(hybrid_search(ctx.db, ctx.project, question, 5), start=1):
    print(f"hit {rank}: {hit.document.filename} p.{hit.chunk.page_number} contains answer: {any(harness.norm(e) in harness.norm(hit.chunk.text) for e in expected)}")

original = answering.run_chat


def spy(*args, **kwargs):
    result = original(*args, **kwargs)
    print("RAW MODEL REPLY:", ascii(result.text))
    return result


answering.run_chat = spy
answer = answering.answer_question(ctx.db, ctx.project, ctx.admin, question, 5, None, "local")
print("found:", answer.found, "| answer:", ascii(answer.answer))
