import re


def _tokens(text: str) -> list[str]:
    return re.findall(r"\w+", text.lower())


def coverage(phrase: str, text: str) -> float:
    """The share of the phrase's words that appear in the text."""
    words = _tokens(phrase)
    if not words:
        return 0.0
    available = set(_tokens(text))
    return sum(1 for word in words if word in available) / len(words)


def quote_supported(quote: str, text: str) -> bool:
    return len(_tokens(quote)) >= 3 and coverage(quote, text) >= 0.8


def name_supported(name: str, text: str) -> bool:
    return coverage(name, text) == 1.0


def phrase_supported(phrase: str, text: str) -> bool:
    return coverage(phrase, text) >= 0.8
