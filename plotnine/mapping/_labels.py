from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import fields
from typing import Any

import narwhals as nw
import numpy as np

from .. import _frame as frame
from ..iapi import labels_view
from ._asis import is_asis, is_literal_expression
from ._expression import root_column
from .evaluation import stage

_LABEL_NAMES = {f.name for f in fields(labels_view)}


def make_labels(mapping: Mapping[str, Any]) -> labels_view:
    """
    Infer default axis and legend titles from aesthetic mappings

    Parameters
    ----------
    mapping :
        Expressions or values mapped to each aesthetic.

    Returns
    -------
    :
        Default titles for the mapped aesthetics. A title stays unset
        when it cannot be inferred before evaluating the mapping.
    """
    return labels_view(
        **{
            str(ae): _label(value)
            for ae, value in mapping.items()
            if ae in _LABEL_NAMES
        }
    )


def _label(value: Any) -> str | None:
    if isinstance(value, stage):
        if value.after_stat is not None:
            value = value.after_stat
        elif value.start is not None:
            return _value_label(value.start)
        elif value.after_scale is not None:
            value = value.after_scale
        else:
            raise ValueError("Unknown mapping")
        return _expr_label(value) if isinstance(value, nw.Expr) else value

    return _value_label(value)


def _value_label(value: Any) -> str | None:
    if is_asis(value) or is_literal_expression(value):
        return None
    if isinstance(value, str):
        return value
    if isinstance(value, nw.Expr):
        return _expr_label(value)
    if (series := frame.as_series(value)) is not None:
        return series.name or None
    if not isinstance(value, Iterable):
        return str(value)
    if isinstance(value, Sequence) and len(value) == 1:
        return str(value[0])
    return None


def _expr_label(expr: nw.Expr) -> str | None:
    """
    Infer a label without evaluating a Narwhals expression

    Show sums and products in operand order. An alias replaces the
    expression it names. Leave the label unset when it would require
    data or a user callback.
    """
    operators = {"__add__": ("+", 1), "__mul__": ("*", 2)}
    numeric = (int, float, np.integer, np.floating)
    atom = 3

    def parse(value: object) -> tuple[str | None, int]:
        if isinstance(value, numeric):
            return str(value), atom
        if not isinstance(value, nw.Expr):
            return None, atom

        nodes = value._nodes
        root = root_column(value)

        name = root
        label = (root, atom)
        remaining = enumerate(nodes[1:], start=1)
        for i, node in remaining:
            op = node.name
            if op in operators:
                symbol, level = operators[op]
                (other,) = node.exprs
                lhs, rhs = label, parse(other)
                # Narwhals records 2 * x as (x * 2).alias("literal").
                if (
                    isinstance(other, numeric)
                    and i + 1 < len(nodes)
                    and nodes[i + 1].name == "alias"
                    and nodes[i + 1].kwargs["name"] == "literal"
                ):
                    next(remaining)
                    name = "literal"
                    lhs, rhs = rhs, lhs
                left, left_level = lhs
                right, right_level = rhs
                if left is None or right is None:
                    label = (None, atom)
                    continue
                if left_level < level:
                    left = f"({left})"
                if right_level <= level:
                    right = f"({right})"
                label = (f"{left} {symbol} {right}", level)
                continue

            if op == "alias":
                alias = node.kwargs["name"]
                name = alias if isinstance(alias, str) else None
            elif op == "name.keep":
                name = root
            elif op in ("name.prefix", "name.suffix"):
                # Older Polars versions apply these to the original name.
                if name != root or name is None:
                    name = None
                elif op == "name.prefix":
                    name = node.kwargs["prefix"] + name
                else:
                    name = name + node.kwargs["suffix"]
            elif node.kind.name not in (
                "AGGREGATION",
                "ORDERABLE_AGGREGATION",
            ):
                name = None
            label = (name, atom)
        return label

    # The display text loses punctuation. If the private node format
    # changes, an optional title must not prevent the plot from drawing.
    try:
        return parse(expr)[0]
    except (AttributeError, IndexError, KeyError, TypeError, ValueError):
        return None
