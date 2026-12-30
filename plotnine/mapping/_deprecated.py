from __future__ import annotations

import re
from typing import Any

from .evaluation import after_stat

_STAT = re.compile(r"\bstat\(")
_DOTS = re.compile(r"\.\.([a-zA-Z0-9_]+)\.\.")


def convert_deprecated_aes(mapping: dict[str, Any]) -> None:
    """
    Convert legacy statistical mappings to `after_stat` in place

    Parameters
    ----------
    mapping :
        Aesthetic mappings that may contain `stat(count)` or `..count..`
        in string expressions.
    """
    for name, value in mapping.items():
        if not isinstance(value, str):
            continue

        expr, dots = _DOTS.subn(r"\1", value)
        expr, calls = _STAT.subn("", expr)
        if calls:
            expr = _strip_unmatched_parens(expr)
        if dots or calls:
            mapping[name] = after_stat(expr)


def _strip_unmatched_parens(expr: str) -> str:
    """
    Remove unmatched closing parentheses left by stripping `stat(`
    """
    depth = 0
    result = []
    for char in expr:
        if char == "(":
            depth += 1
        elif char == ")":
            if depth == 0:
                continue
            depth -= 1
        result.append(char)
    return "".join(result)
