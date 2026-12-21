"""Tiny text utilities shared by retrieval and intent rules (stdlib only)."""
import re

_STOP = set(
    "a an the is are was were be to of and or in on at for my me i you your we our it this that do does did can "
    "could would will how what when where which who please hi hello hey thanks thank".split()
)
_WORD = re.compile(r"[a-z0-9]+")


def tokens(text: str) -> list[str]:
    return [w for w in _WORD.findall(text.lower()) if w not in _STOP]


def stem(word: str) -> str:
    """Very small suffix stripper; good enough for a demo KB, not a real stemmer."""
    for suffix in ("ing", "ed", "es", "s"):
        if len(word) > len(suffix) + 2 and word.endswith(suffix):
            return word[: -len(suffix)]
    return word


def stems(text: str) -> set[str]:
    return {stem(w) for w in tokens(text)}
