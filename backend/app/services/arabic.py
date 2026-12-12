import json
import re
from functools import lru_cache
from pathlib import Path

_MARKS = re.compile("[\u064b-\u065f\u0670\u0640]")  # vowel marks, dagger alef, tatweel
_LETTERS = str.maketrans(
    {
        "\u0622": "\u0627",  # alef with madda -> alef
        "\u0623": "\u0627",  # alef with hamza above
        "\u0625": "\u0627",  # alef with hamza below
        "\u0671": "\u0627",  # alef wasla
        "\u0649": "\u064a",  # alef maqsura -> yeh
        "\u0629": "\u0647",  # teh marbuta -> heh
    }
)
_DIGITS = str.maketrans(
    {chr(0x0660 + i): str(i) for i in range(10)} | {chr(0x06F0 + i): str(i) for i in range(10)}
)
ARABIC_LETTER = re.compile("[\u0621-\u064a\u0671-\u06d3]")
_PREFIXES = "\u0648\u0641\u0628\u0644\u0643"  # waw, feh, beh, lam, kaf
_ARTICLE = "\u0627\u0644"  # al-
_LEXICON = Path(__file__).with_name("arabic_lexicon.json")


def strip_marks(text: str) -> str:
    return _MARKS.sub("", text)


def fold_digits(text: str) -> str:
    return text.translate(_DIGITS)


def fold_arabic(text: str) -> str:
    """Make spelling variants comparable: no vowel marks, one alef, one yeh and heh, ASCII digits."""
    return fold_digits(strip_marks(text)).translate(_LETTERS)


def word_forms(token: str) -> set[str]:
    """The word plus versions without a one-letter prefix or the article (for matching)."""
    forms = {token}
    for _ in range(2):
        for form in list(forms):
            if len(form) > 2 and form[0] in _PREFIXES:
                forms.add(form[1:])
            if form.startswith(_ARTICLE) and len(form) > 4:
                forms.add(form[2:])
    return forms


@lru_cache(maxsize=1)
def _lexicon() -> dict:
    with _LEXICON.open(encoding="utf-8") as handle:
        return json.load(handle)


def month_names() -> dict[str, str]:
    return dict(_lexicon()["month_names"])


@lru_cache(maxsize=1)
def risk_words() -> frozenset[str]:
    return frozenset(fold_arabic(word) for word in _lexicon()["risk_words"])


@lru_cache(maxsize=1)
def dependency_cues() -> tuple[frozenset[str], tuple[str, ...]]:
    folded = [fold_arabic(cue) for cue in _lexicon()["dependency_cues"]]
    return frozenset(c for c in folded if " " not in c), tuple(c for c in folded if " " in c)


@lru_cache(maxsize=1)
def hedge_words() -> frozenset[str]:
    return frozenset(fold_arabic(word) for word in _lexicon()["hedge_words"])


def is_mostly_arabic(text: str) -> bool:
    letters = [c for c in text if c.isalpha()]
    return bool(letters) and sum(1 for c in letters if ARABIC_LETTER.match(c)) / len(letters) >= 0.5


def not_found_message() -> str:
    return _lexicon()["not_found"]