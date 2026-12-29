"""Small things learned from written examples: a few hundred numbers each, applied to what a message means.

The little model that finds memories does the reading. These only add up its answer, so they cost nothing to run. `evaluation/train.py` works the numbers out.
"""
from __future__ import annotations

import json
import math
import re
from functools import lru_cache
from pathlib import Path


@lru_cache(maxsize=None)
def _numbers(name: str) -> dict[str, tuple[list[float], float]]:
    """{what it might be: (weights, start)}. With only one thing to tell, its name is ''."""
    try:
        found = json.loads((Path(__file__).parent / f"{name}.json").read_text())
        return {k: (v["weights"], v["start"]) for k, v in found["kinds"].items()} if "kinds" in found else {"": (found["weights"], found["start"])}
    except (OSError, ValueError, KeyError):
        return {}


def plainer(text: str) -> str:
    """The message as the numbers were learned: without his name at the front, and in small letters."""
    return re.sub(r"\s+", " ", re.sub(r"^\W*(?:(?:hey|hi|oi|right|so|ok|mate)\W+)?(?:dave|captain|skipper)\b\W*", "", text, flags=re.I)).strip()[:400].lower()


def sums(name: str, vector, signs) -> dict[str, float]:
    """The raw totals. Above nought is more likely than not, when each thing was learned by itself."""
    if not vector:
        return {}
    row = [*vector, *signs]
    return {kind: start + sum(w * v for w, v in zip(weights, row)) for kind, (weights, start) in _numbers(name).items() if len(weights) == len(row)}


def scores(name: str, vector, signs) -> dict[str, float]:
    """From 0 to 1 for each thing it might be, adding up to 1 if there are several, or nothing at all if that can't be worked out."""
    totals = sums(name, vector, signs)
    if len(totals) == 1:
        return {kind: 1 / (1 + math.exp(-total)) for kind, total in totals.items()}
    top = max(totals.values(), default=0.0)
    parts = {kind: math.exp(total - top) for kind, total in totals.items()}
    return {kind: part / sum(parts.values()) for kind, part in parts.items()}


def score(name: str, vector, signs) -> float:
    return scores(name, vector, signs).get("", 0.0)
