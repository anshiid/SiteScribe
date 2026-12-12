import re
from datetime import date, datetime, time

from dateparser.search import search_dates

from app.services.arabic import ARABIC_LETTER, fold_digits, month_names, strip_marks

_MONTHS = month_names()
_MONTH_NAMES = "|".join(re.escape(name) for name in sorted(_MONTHS, key=len, reverse=True))
_DAY_MONTH = re.compile(r"(?<!\w)(\d{1,2})\s+(" + _MONTH_NAMES + r")(?!\w)")


def _prepare(text: str) -> str:
    """Drop vowel marks and rewrite Levant month names as names the date parser knows."""
    return _DAY_MONTH.sub(lambda m: f"{m.group(1)} {_MONTHS[m.group(2)]}", strip_marks(text))


def _plausible(result: date, text: str) -> bool:
    """In Arabic text the parser can latch onto a stray word and return the reference date.
    If the text contains numbers, the resolved day must be one of them."""
    if not ARABIC_LETTER.search(text):
        return True
    numbers = {int(n) for n in re.findall(r"\d+", fold_digits(text))}
    return not numbers or result.day in numbers


def resolve_due(due_text: str, reference: date) -> date | None:
    """Turn deadline wording into a date, relative to the document's reference date."""
    text = (due_text or "").strip()
    if not text:
        return None
    settings = {
        "RELATIVE_BASE": datetime.combine(reference, time.min),
        "PREFER_DATES_FROM": "future",
        "DATE_ORDER": "DMY",
        "RETURN_AS_TIMEZONE_AWARE": False,
    }
    try:
        found = search_dates(_prepare(text), settings=settings)
    except Exception:  # noqa: BLE001 - any parser failure means no date found
        return None
    if not found:
        return None
    result = found[0][1].date()
    return result if _plausible(result, text) else None
