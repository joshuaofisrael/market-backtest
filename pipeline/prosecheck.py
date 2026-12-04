"""Reject em dashes, en dashes, and spaced hyphens in published prose."""

from __future__ import annotations

import re

BAD = re.compile(
    r"\u2014|\u2013|&mdash;|&ndash;|&#8211;|&#8212;|&#x2013;|&#x2014;|(?: - )"
)


def problems(text: str) -> list[str]:
    found = []
    for match in BAD.finditer(text):
        start = max(0, match.start() - 40)
        end = min(len(text), match.end() + 40)
        found.append(text[start:end].replace("\n", " "))
        if len(found) >= 8:
            break
    return found
