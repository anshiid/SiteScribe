from datetime import date, datetime, time

from dateparser.search import search_dates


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
        found = search_dates(text, settings=settings)
    except Exception:  # noqa: BLE001 - any parser failure means no date found
        return None
    if not found:
        return None
    return found[0][1].date()
