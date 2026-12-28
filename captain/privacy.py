"""Keeps personal memories on the home server.

Everything that comes out of memory is stamped with an invisible mark. The two places where text can leave the server, the online models and the lookups,
refuse anything that carries the mark. The rest of the program already leaves memories out, so this only matters if a mistake is ever made there.
"""
from __future__ import annotations

import re
from typing import Any

MARK = "\u2063"                 # INVISIBLE SEPARATOR. Taken out of everything people type, so only the program can add it


class Private(Exception):
    """Something personal was about to leave the server. It was stopped."""


def private(text: str) -> str:
    return f"{MARK}{text}{MARK}" if text else ""


def unmark(value: Any) -> Any:
    """The same thing without the marks, for the home model."""
    if isinstance(value, str):
        return value.replace(MARK, "")
    if isinstance(value, dict):
        return {k: unmark(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [unmark(v) for v in value]
    return value


def marked(value: Any) -> bool:
    if isinstance(value, str):
        return MARK in value
    if isinstance(value, dict):
        return any(marked(v) for pair in value.items() for v in pair)
    return isinstance(value, (list, tuple)) and any(marked(v) for v in value)


def _words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", unmark(text).lower().replace("'", "").replace("’", ""))


def copied(text: str, secret: str, run: int = 5) -> bool:
    """Whether a stretch of `secret` has been repeated word for word, as when somebody pastes one of his private replies."""
    ours, theirs = _words(text), " " + " ".join(_words(secret)) + " "
    if len(theirs.split()) < run:
        return False
    return any(f" {' '.join(ours[i:i + run])} " in theirs for i in range(len(ours) - run + 1))


COMMON = frozenset("the and for with has have had that this from into they them their his her him she you your are was were not but can will would what when where which how why who its is in on at to of a an or as by be do "
                   "does did it if so no yes about than then there here now one two new old use uses used using get got make made like likes want wants need needs most more some any all out off up down over".split())


def only_said(query: str, secrets: list[str], said: str) -> str:
    """A search written by the home model, minus any word that he can only have got from memory."""
    heard = set(_words(said))
    known = {w for secret in secrets for w in _words(secret)} - heard - COMMON
    return " ".join(w for w in query.split() if not known & set(_words(w)))
