import re


def normalize_name(value: str) -> str:
    return " ".join(re.sub(r"[^\w\s]", " ", (value or "").lower()).split())


def match_owner(name: str, members: list):
    """Return the one project member this name clearly refers to, or None."""
    target = normalize_name(name)
    if not target:
        return None
    exact = [m for m in members if normalize_name(m.full_name) == target]
    if len(exact) == 1:
        return exact[0]
    if len(target.split()) == 1:
        first = [m for m in members if normalize_name(m.full_name).split(" ")[0] == target]
        if len(first) == 1:
            return first[0]
    return None
