"""Deterministic natural-language food entry.

Splits a free-text description into independent food candidates. This is the
no-AI fallback (and the only parser in this environment): it never invents
nutrition, it only separates what the user typed.
"""

from __future__ import annotations

import re

_SPLIT = re.compile(r"\s*(?:,|;|\n|\band\b|\bplus\b|\+)\s*", re.IGNORECASE)
_BULLET = re.compile(r"^\s*(?:\d+[.)]|[-*•])\s*")
_LEADING_QTY = re.compile(
    r"^(?:about\s+)?(\d+(?:\.\d+)?)\s*(g|gm|gms|grams?|kg|ml|cups?|bowls?|plates?|pieces?|pcs?|slices?|glasses?)\b[\s,:-]*",
    re.IGNORECASE,
)
_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6}


def _clean_name(raw: str) -> tuple[str, str | None]:
    text = _BULLET.sub("", raw).strip(" .")
    note = None
    match = _LEADING_QTY.match(text)
    if match:
        note = f"{match.group(1)} {match.group(2)}"
        text = text[match.end():].strip()
    # "2 eggs" -> note 2, name eggs
    word = text.split(" ", 1)
    if len(word) == 2 and word[0].lower() in _WORDS:
        note = f"{_WORDS[word[0].lower()]} ×"
        text = word[1]
    return text.strip(" ."), note


def parse_food_text(text: str, max_items: int = 20) -> list[dict]:
    """Split text into candidate descriptions.

    Returns [{name, raw, note}]. Empty/duplicate entries are removed, order is
    preserved. Nothing is looked up here.
    """
    if not text or not text.strip():
        return []
    parts = [p for p in _SPLIT.split(text.strip()) if p and p.strip()]
    candidates = []
    seen = set()
    for part in parts[:max_items]:
        name, note = _clean_name(part)
        if not name:
            continue
        key = name.lower()
        if key in seen:
            continue
        seen.add(key)
        candidates.append({"name": name, "raw": part.strip(), "note": note})
    return candidates
