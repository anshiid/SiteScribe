import json
from pathlib import Path

import pymupdf
import pytest
from docx import Document as DocxDocument

from evals.run import match, norm, prf, similarity

EVALS = Path(__file__).resolve().parents[1] / "evals"
SAMPLES = EVALS / "samples"
GOLD = json.loads((EVALS / "gold.json").read_text(encoding="utf-8-sig"))
FILES = [d["file"] for d in GOLD["documents"]]
samples_ready = all((SAMPLES / name).exists() for name in FILES)
needs_samples = pytest.mark.skipif(not samples_ready, reason="run: python -m evals.make_sample_data")


def read_pages(name):
    path = SAMPLES / name
    if path.suffix == ".pdf":
        with pymupdf.open(path) as pdf:
            return [page.get_text("text") for page in pdf]
    if path.suffix == ".docx":
        document = DocxDocument(str(path))
        return ["\n".join(p.text for p in document.paragraphs)]
    return [path.read_text(encoding="utf-8")]


def test_similar_titles_score_high_and_unrelated_ones_low():
    assert similarity("Submit the building permit application", "Submit building permit application") > 0.85
    assert similarity("Submit the building permit application", "Order steel from the supplier") < 0.5
    assert similarity("", "anything") == 0.0


def test_matching_is_one_to_one_and_best_first():
    predicted = ["Order steel", "Order steel now", "Book crane"]
    gold = ["Order steel", "Book the crane"]
    pairs = match(predicted, gold, lambda p: p, lambda g: g)
    assert sorted((i, j) for i, j, _ in pairs) == [(0, 0), (2, 1)]


def test_precision_recall_and_f1():
    result = prf(3, 4, 6)
    assert result["precision"] == 0.75
    assert result["recall"] == 0.5
    assert result["f1"] == 0.6
    assert prf(0, 0, 0)["f1"] == 0.0


def test_gold_is_internally_consistent():
    members = {name.split()[0].lower() for name in GOLD["project"]["members"]}
    for task in GOLD["tasks"]:
        assert task["document"] in FILES
        assert task["owner"].split()[0].lower() in members
        assert len(task["due"]) == 10
    for item in [*GOLD["risks"], *GOLD["dependencies"]]:
        assert item["document"] in FILES
    for question in GOLD["questions"]:
        assert bool(question["source"]) == bool(question["answer_contains"])


@needs_samples
def test_every_expected_item_appears_in_its_document():
    texts = {name: norm(" ".join(read_pages(name))) for name in FILES}
    for kind in ("tasks", "risks", "dependencies"):
        for item in GOLD[kind]:
            assert norm(item["evidence"]) in texts[item["document"]], (kind, item["evidence"])


@needs_samples
def test_every_expected_answer_appears_in_its_source_and_page():
    for question in GOLD["questions"]:
        if not question["source"]:
            continue
        pages = [norm(page) for page in read_pages(question["source"])]
        text = " ".join(pages)
        assert any(norm(a) in text for a in question["answer_contains"]), question["question"]
        if question.get("source_page"):
            page = pages[question["source_page"] - 1]
            assert any(norm(a) in page for a in question["answer_contains"]), question["question"]

