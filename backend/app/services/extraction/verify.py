import re

from app.services.arabic import ARABIC_LETTER, fold_arabic, risk_words, word_forms


def _tokens(text: str) -> list[str]:
    return re.findall(r"\w+", fold_arabic(text.lower()))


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


STOPWORDS = {"the", "a", "an", "of", "on", "to", "for", "and", "in", "at", "by", "is", "be", "all"}


STOPWORDS |= {  # Arabic filler words, after spelling folding
    "\u0641\u064a", "\u0645\u0646", "\u0639\u0644\u064a", "\u0627\u0644\u064a", "\u0639\u0646", "\u0645\u0639",
    "\u0627\u0646", "\u0627\u0648", "\u0647\u0630\u0627", "\u0647\u0630\u0647",
}


def title_coverage(title: str, quote: str) -> float:
    """The share of a task title's main words found in a quote. Word endings are ignored
    (approved matches approval) by comparing the first five letters; Arabic spellings are
    folded and the article and one-letter prefixes are ignored."""
    words = {w for w in re.findall(r"\w+", fold_arabic(title.lower())) if w not in STOPWORDS}
    if not words:
        return 0.0
    quote_stems = {
        form[:5] for w in re.findall(r"\w+", fold_arabic(quote.lower())) for form in word_forms(w)
    }
    return sum(1 for word in words if any(form[:5] in quote_stems for form in word_forms(word))) / len(words)


RISK_WORDS = {
    "delay", "delayed", "delays", "delaying", "late", "slow", "slower", "slowly",
    "risk", "risks", "risky", "problem", "problems", "issue", "issues",
    "blocked", "blocks", "blocking", "blocker", "hazard", "hazards", "critical",
    "urgent", "shortage", "shortages", "shortfall", "lack", "lacks", "lacking",
    "missing", "missed", "without", "failed", "fails", "failure", "overrun",
    "overruns", "exceed", "exceeds", "exceeded", "congestion", "worried", "worry",
    "concern", "concerns", "concerned", "unsafe", "danger", "dangerous", "injury",
    "injuries", "accident", "accidents", "dispute", "disputes", "stuck", "stalled",
    "stop", "stopped", "halt", "halted", "rejected", "defect", "defects",
    "damage", "damaged", "may", "might", "could", "unless", "uncertain", "unclear", "not",
}


def has_risk_language(quote: str) -> bool:
    """A risk sentence should say that something is wrong, late or uncertain. Sentences that
    only describe an order of work or a plan do not. English and Arabic are judged; other
    languages are not judged yet."""
    letters = [c for c in quote if c.isalpha()]
    if not letters:
        return True
    arabic = sum(1 for c in letters if ARABIC_LETTER.match(c))
    if arabic / len(letters) >= 0.5:
        known = risk_words()
        tokens = re.findall(r"\w+", fold_arabic(quote))
        return any(form in known for token in tokens for form in word_forms(token))
    if sum(1 for c in letters if c.isascii()) / len(letters) < 0.5:
        return True
    return bool(set(re.findall(r"[a-z']+", quote.lower())) & RISK_WORDS)