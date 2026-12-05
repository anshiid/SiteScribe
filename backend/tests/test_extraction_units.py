from datetime import date
from types import SimpleNamespace

from app.services.extraction.dates import resolve_due
from app.services.extraction.owners import match_owner
from app.services.extraction.tasks import parse_tasks
from app.services.extraction.verify import name_supported, quote_supported

REFERENCE = date(2026, 12, 1)


def person(user_id, name):
    return SimpleNamespace(id=user_id, full_name=name)


def test_absolute_dates_are_resolved():
    assert resolve_due("by 15 December 2026", REFERENCE) == date(2026, 12, 15)


def test_dates_are_read_day_first():
    assert resolve_due("03/04/2026", REFERENCE) == date(2026, 4, 3)


def test_relative_dates_use_the_reference_date():
    resolved = resolve_due("by Friday", REFERENCE)
    assert resolved is not None
    assert resolved >= REFERENCE


def test_empty_or_vague_deadlines_give_no_date():
    assert resolve_due("", REFERENCE) is None
    assert resolve_due("as soon as possible", REFERENCE) is None


def test_owner_matching_is_conservative():
    members = [person(1, "Ahmed Khan"), person(2, "Sara Ali"), person(3, "Sara Hassan")]
    assert match_owner("Ahmed", members).id == 1
    assert match_owner("ahmed khan", members).id == 1
    assert match_owner("Sara Ali", members).id == 2
    assert match_owner("Sara", members) is None
    assert match_owner("Zed", members) is None
    assert match_owner("", members) is None


def test_quotes_must_appear_in_the_source():
    text = "Ahmed will deliver the permit by 15 December."
    assert quote_supported("Ahmed will deliver the permit by 15 December.", text)
    assert quote_supported("ahmed WILL deliver the permit", text)
    assert not quote_supported("The CEO ordered everyone to leave", text)
    assert not quote_supported("Ahmed", text)


def test_names_must_appear_in_the_source():
    text = "Ahmed will deliver the permit."
    assert name_supported("Ahmed", text)
    assert not name_supported("Zed", text)


def test_parse_tasks_is_tolerant():
    assert parse_tasks('{"tasks": [{"title": "A"}]}') == [{"title": "A"}]
    assert parse_tasks('Here you go: {"tasks": []} thanks') == []
    assert parse_tasks("not json") is None
    assert parse_tasks('{"other": 1}') is None


def test_owner_from_text_needs_exactly_one_member():
    from app.services.extraction.owners import owner_from_text

    members = [person(1, "Ahmed Khan"), person(2, "Sara Ali"), person(3, "Sara Hassan")]
    assert owner_from_text("Ahmed will deliver the permit.", members).id == 1
    assert owner_from_text("Sara will book the crane.", members) is None
    assert owner_from_text("Ahmed will brief Sara.", members) is None
    assert owner_from_text("Nobody is named here.", members) is None
