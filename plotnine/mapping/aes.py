from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from contextlib import suppress
from copy import deepcopy
from dataclasses import fields
from functools import cached_property
from typing import TYPE_CHECKING, Any

import narwhals as nw
import numpy as np
from mizani._colors.utils import is_color_tuple

from .._utils import frame
from ..iapi import labels_view
from ._asis import is_asis, is_literal_expression
from .evaluation import after_stat, stage

if TYPE_CHECKING:
    from typing import Protocol, TypeVar

    from plotnine._utils.frame import DataFrame

    class ColorOrColour(Protocol):
        color: Any
        colour: Any

    THasAesNames = TypeVar(
        "THasAesNames",
        bound=Sequence[str] | dict[str, Any] | ColorOrColour,
    )

__all__ = ("aes",)

X_AESTHETICS = {"x", "xmin", "xmax", "xend", "xintercept"}
Y_AESTHETICS = {"y", "ymin", "ymax", "yend", "yintercept"}

# Counterparts for transposing every position aesthetic between dimensions.
# Bounds, endpoints, and intercepts must move with `x` and `y`.
TRANSPOSED_POSITION_AESTHETICS = {
    **{aes: f"y{aes[1:]}" for aes in X_AESTHETICS},
    **{aes: f"x{aes[1:]}" for aes in Y_AESTHETICS},
}

ALL_AESTHETICS = {
    "alpha",
    "angle",
    "color",
    "colour",
    "fill",
    "group",
    "intercept",
    "label",
    "lineheight",
    "linetype",
    "lower",
    "middle",
    "radius",
    "sample",
    "shape",
    "size",
    "slope",
    "stroke",
    "subgroup",
    "upper",
    "weight",
    *X_AESTHETICS,
    *Y_AESTHETICS,
}

POSITION_AESTHETICS = X_AESTHETICS | Y_AESTHETICS

SCALED_AESTHETICS = {
    "x",
    "y",
    "alpha",
    "color",
    "colour",
    "fill",
    "linetype",
    "shape",
    "size",
    "stroke",
}

NO_GROUP = -1

# Aesthetics modifying searchers, DEPRECATED
STAT_RE = re.compile(r"\bstat\(")
DOTS_RE = re.compile(r"\.\.([a-zA-Z0-9_]+)\.\.")


class aes(dict[str, Any]):
    """
    Create aesthetic mappings

    Parameters
    ----------
    x : str | array_like | scalar
        x aesthetic mapping
    y : str | array_like | scalar
        y aesthetic mapping
    **kwargs : Any
        Other aesthetic mappings

    Notes
    -----
    Only the **x** and **y** aesthetic mappings can be specified as
    positional arguments. All the rest must be keyword arguments.

    The value of each mapping must be one of:

    - **str**

      ```python
       import pandas as pd
       import numpy as np

       arr = [11, 12, 13]
       df = pd.DataFrame({
           "alpha": [1, 2, 3],
           "beta": [1, 2, 3],
           "gam ma": [1, 2, 3]
       })

       # Refer to a column in a dataframe
       ggplot(df, aes(x="alpha", y="beta"))
       ```

    - **array_like**

      ```python
      # A variable
      ggplot(df, aes(x="alpha", y=arr))

      # or an inplace list
      ggplot(df, aes(x="alpha", y=[4, 5, 6]))
      ```

      When you pass a pandas `Series` directly to `aes()`, plotnine
      matches its values to rows by position. To match by index label,
      align the Series with the dataframe first.

      ```python
      series = pd.Series([5, 6, 7], index=[1, 2, 0])
      ggplot(df, aes(x="alpha", y=series))                    # 5, 6, 7
      ggplot(df, aes(x="alpha", y=series.reindex(df.index)))  # 7, 5, 6
      ```

    - **scalar**

      ```python
      # A scalar value/variable
      ggplot(df, aes(x="alpha", y=4))

      # The above statement is equivalent to
      ggplot(df, aes(x="alpha", y=[4, 4, 4]))
      ```

    - **Narwhals expression**

      ```python
      import narwhals as nw

      ggplot(df, aes(x="alpha", y=nw.col("beta") * 2))
      ggplot(df, aes(x="alpha", y=nw.col("beta").cum_sum()))
      ```

      A [narwhals expression](https://narwhals-dev.github.io/narwhals/api-reference/expr/)
      works with the dataframes of every library that narwhals
      supports, e.g. pandas and polars.

    - **String expression**

      ```python
      ggplot(df, aes(x="alpha", y="2*beta"))
      ggplot(df, aes(x="alpha", y="np.sin(beta)"))
      # Only for pandas dataframes, which have an index
      ggplot(df, aes(x="df.index", y="beta"))

      # If `count` is an aesthetic calculated by a stat
      ggplot(df, aes(x="alpha", y=after_stat("count")))
      ggplot(df, aes(x="alpha", y=after_stat("count/np.max(count)")))
      ```

      The strings in the expression can refer to;

        1. columns in the dataframe
        2. variables in the namespace
        3. aesthetic values (columns) calculated by the `stat`

      with the column names having precedence over the variables.
      For expressions, columns in the dataframe that are mapped to
      must have names that would be valid python variable names.

      In `aes(y="f(x + 1)")`, plotnine adds one to each value of
      `x` and calls `f` once each time it evaluates the mapping.
      With pandas or Polars data, `f` receives a `Series` from that
      library. With a PyArrow table, it receives a `ChunkedArray`.
      If `f` raises an exception, plotnine passes it on without
      retrying the call.

      Use `aes(y="f(np.asarray(x))")` if `f` needs a NumPy array.
      You can also use native column methods, such as
      `aes(label="name.str.upper()")` with pandas.

      This is okay:

      ```python
      # "gam ma" is a column in the dataframe
      ggplot(df, aes(x="df.index", y="gam ma"))
      ```

      While this is not:

      ```python
      # "gam ma" is a column in the dataframe, but not
      # valid python variable name
      ggplot(df, aes(x="df.index", y="np.sin(gam ma)"))
      ```

    `aes` has 3 internal functions that you can use in your expressions
    when transforming the variables.

      1. [](:func:`~plotnine.mapping._eval_environment.factor`)
      1. [](:func:`~plotnine.mapping._eval_environment.reorder`)
      1. [](:func:`~plotnine.I`)

    **The group aesthetic**

    `group` is a special aesthetic that the user can *map* to.
    It is used to group the plotted items. If not specified, it
    is automatically computed and in most cases the computed
    groups are sufficient. However, there may be cases were it is
    handy to map to it.

    See Also
    --------
    plotnine.after_stat : For how to map aesthetics to variable
        calculated by the stat
    plotnine.after_scale : For how to alter aesthetics after the
        data has been mapped by the scale.
    plotnine.stage : For how to map to evaluate the mapping to
        aesthetics at more than one stage of the plot building pipeline.
    """

    def __init__(self, x=None, y=None, **kwargs):
        xy_kwargs = {k: v for k, v in [("x", x), ("y", y)] if v is not None}
        kwargs = {**xy_kwargs, **rename_aesthetics(kwargs)}
        kwargs = self._convert_deprecated_expr(kwargs)
        self.update(kwargs)

    def __repr__(self):
        items = ", ".join([f"{k}={v!r}" for k, v in self.items()])
        return f"aes({items})"

    def __iter__(self):
        return iter(self.keys())

    def _convert_deprecated_expr(self, kwargs):
        """
        Handle old-style calculated aesthetic expression mappings

        Just converts them to use `stage` e.g.
        "stat(count)" to after_stat(count)
        "..count.." to after_stat(count)
        """
        for name, value in kwargs.items():
            if not isinstance(value, stage) and is_calculated_aes(value):
                _after_stat = strip_calculated_markers(value)
                kwargs[name] = after_stat(_after_stat)
        return kwargs

    @cached_property
    def _starting(self) -> dict[str, Any]:
        """
        Return the subset of aesthetics mapped from the layer data

        The mapping is a dict of the form ``{name: expr}``, i.e the
        stage class has been peeled off.
        """
        d = {}
        for name, value in self.items():
            if not isinstance(value, stage):
                d[name] = value
            elif isinstance(value, stage) and value.start is not None:
                d[name] = value.start

        return d

    @cached_property
    def _calculated(self) -> dict[str, Any]:
        """
        Return only the aesthetics mapped to calculated statistics

        The mapping is a dict of the form ``{name: expr}``, i.e the
        stage class has been peeled off.
        """
        d = {}
        for name, value in self.items():
            if isinstance(value, stage) and value.after_stat is not None:
                d[name] = value.after_stat

        return d

    @cached_property
    def _scaled(self) -> dict[str, Any]:
        """
        Return only the aesthetics mapped to after scaling

        The mapping is a dict of the form ``{name: expr}``, i.e the
        stage class has been peeled off.
        """
        d = {}
        for name, value in self.items():
            if isinstance(value, stage) and value.after_scale is not None:
                d[name] = value.after_scale

        return d

    def __deepcopy__(self, memo):
        """
        Deep copy without copying the environment
        """
        cls = self.__class__
        result = cls.__new__(cls)
        memo[id(self)] = result

        # Just copy the keys and point to the env
        for key, item in self.items():
            result[key] = deepcopy(item, memo)

        return result

    def __radd__(self, other):
        """
        Add aesthetic mappings to ggplot
        """
        self = deepcopy(self)
        other.mapping.update(self)
        return other

    @property
    def labels(self) -> labels_view:
        """
        The labels for this mapping
        """
        return make_labels(self)

    def copy(self):
        return aes(**self)

    def inherit(self, other: dict[str, Any] | aes) -> aes:
        """
        Create a  mapping that inherits aesthetics in other

        Parameters
        ----------
        other: aes | dict[str, Any]
            Default aesthetics

        Returns
        -------
        new : aes
            Aesthetic mapping
        """
        new = self.copy()
        for k in other:
            if k not in self:
                new[k] = other[k]
        return new


def rename_aesthetics(obj: THasAesNames) -> THasAesNames:
    """
    Rename aesthetics in obj

    Parameters
    ----------
    obj :
        Object that contains aesthetics names

    Returns
    -------
    :
        Object that contains aesthetics names
    """
    if isinstance(obj, dict):
        for name in tuple(obj.keys()):
            new_name = name.replace("colour", "color")
            if name != new_name:
                obj[new_name] = obj.pop(name)
    elif isinstance(obj, Sequence):
        T = type(obj)
        return T(s.replace("colour", "color") for s in obj)  # pyright: ignore
    elif obj.color is None and obj.colour is not None:
        obj.color, obj.colour = obj.colour, None

    return obj


def is_calculated_aes(ae: Any) -> bool:
    """
    Return True if Aesthetic expression maps to calculated statistic

    This function is now only used to identify the deprecated versions
    e.g. "..var.." or "stat(var)".

    Parameters
    ----------
    ae : object
        Single aesthetic mapping

    >>> is_calculated_aes("density")
    False

    >>> is_calculated_aes(4)
    False

    >>> is_calculated_aes("..density..")
    True

    >>> is_calculated_aes("stat(density)")
    True

    >>> is_calculated_aes("stat(100*density)")
    True

    >>> is_calculated_aes("100*stat(density)")
    True
    """
    if not isinstance(ae, str):
        return False
    return any(pattern.search(ae) for pattern in (STAT_RE, DOTS_RE))


def strip_stat(value):
    """
    Remove stat function that mark calculated aesthetics

    Parameters
    ----------
    value : object
        Aesthetic value. In most cases this will be a string
        but other types will pass through unmodified.

    Return
    ------
    out : object
        Aesthetic value with the dots removed.

    >>> strip_stat("stat(density + stat(count))")
    density + count

    >>> strip_stat("stat(density) + 5")
    density + 5

    >>> strip_stat("5 + stat(func(density))")
    5 + func(density)

    >>> strip_stat("stat(func(density) + var1)")
    func(density) + var1

    >>> strip_stat("stat + var1")
    stat + var1

    >>> strip_stat(4)
    4
    """

    def strip_hanging_closing_parens(s):
        """
        Remove leftover  parens
        """
        # Use and integer stack to track parens
        # and ignore leftover closing parens
        stack = 0
        idx = []
        for i, c in enumerate(s):
            if c == "(":
                stack += 1
            elif c == ")":
                stack -= 1
                if stack < 0:
                    idx.append(i)
                    stack = 0
                    continue
            yield c

    with suppress(TypeError):
        if STAT_RE.search(value):
            value = re.sub(r"\bstat\(", "", value)
            value = "".join(strip_hanging_closing_parens(value))

    return value


def strip_dots(value):
    """
    Remove dots(if any) that mark calculated aesthetics

    Parameters
    ----------
    value : object
        Aesthetic value. In most cases this will be a string
        but other types will pass through unmodified.

    Return
    ------
    out : object
        Aesthetic value with the dots removed.
    """
    with suppress(TypeError):
        value = DOTS_RE.sub(r"\1", value)
    return value


def strip_calculated_markers(value):
    """
    Remove markers for calculated aesthetics

    Parameters
    ----------
    value : object
        Aesthetic value. In most cases this will be a string
        but other types will pass through unmodified.

    Return
    ------
    out : object
        Aesthetic value with the dots removed.
    """
    return strip_stat(strip_dots(value))


def aes_to_scale(var: str):
    """
    Look up the scale that should be used for a given aesthetic
    """
    if var in {"x", "xmin", "xmax", "xend", "xintercept"}:
        var = "x"
    elif var in {"y", "ymin", "ymax", "yend", "yintercept"}:
        var = "y"
    return var


def is_position_aes(vars_: Sequence[str]):
    """
    Figure out if an aesthetic is a position aesthetic or not
    """
    return all(aes_to_scale(v) in {"x", "y"} for v in vars_)


def make_labels(mapping: dict[str, Any] | aes) -> labels_view:
    """
    Convert aesthetic mapping into text labels
    """

    def _nice_label(value: Any) -> str | None:
        if is_asis(value) or is_literal_expression(value):
            return None
        elif isinstance(value, str):
            return value
        elif isinstance(value, nw.Expr):
            return _expr_label(value)
        elif (s := frame.as_series(value)) is not None:
            return s.name or None
        elif not isinstance(value, Iterable):
            return str(value)
        elif isinstance(value, Sequence) and len(value) == 1:
            return str(value[0])
        else:
            return None

    def _make_label(value: Any) -> str | None:
        if not isinstance(value, stage):
            return _nice_label(value)
        if value.after_stat is not None:
            value = value.after_stat
        elif value.start is not None:
            if not isinstance(value.start, nw.Expr):
                return _nice_label(value)
            value = value.start
        elif value.after_scale is not None:
            value = value.after_scale
        else:
            raise ValueError("Unknown mapping")
        return _expr_label(value) if isinstance(value, nw.Expr) else value

    valid_names = {f.name for f in fields(labels_view)}
    return labels_view(
        **{
            str(ae): _make_label(label)
            for ae, label in mapping.items()
            if ae in valid_names
        }
    )


class RepeatAesthetic:
    """
    Repeat an Aeshetic a given number of times

    The methods in this class know how to create sequences of aesthetics
    whose values may not be scalar.

    Some aesthetics may have valid values that are not scalar. e.g.
    sequences. Inserting one of such a value in a dataframe as a column
    would either lead to the wrong input or fail. The s
    """

    @staticmethod
    def linetype(value: Any, n: int) -> Sequence[Any]:
        """
        Repeat linetypes
        """
        named = {
            "solid",
            "dashed",
            "dashdot",
            "dotted",
            "_",
            "--",
            "-.",
            ":",
            "none",
            " ",
            "",
        }
        if value in named:
            return [value] * n

        # tuple of the form (offset, (on, off, on, off, ...))
        # e.g (0, (1, 2))
        if (
            isinstance(value, tuple)
            and isinstance(value[0], int)
            and isinstance(value[1], tuple)
            and len(value[1]) % 2 == 0
            and all(isinstance(x, int) for x in value[1])
        ):
            return [value] * n

        raise ValueError(f"{value} is not a known linetype.")

    @staticmethod
    def color(value: Any, n: int) -> Sequence[Any]:
        """
        Repeat colors
        """
        if isinstance(value, str):
            return [value] * n
        if is_color_tuple(value):
            return [tuple(value)] * n

        raise ValueError(f"{value} is not a known color.")

    fill = color

    @staticmethod
    def shape(value: Any, n: int) -> Any:
        """
        Repeat shapes
        """
        if isinstance(value, str):
            return [value] * n
        # tuple of the form (numsides, style, angle)
        # where style is in the range [0, 3]
        # e.g (4, 1, 45)
        if (
            isinstance(value, tuple)
            and all(isinstance(x, int) for x in value)
            and 0 <= value[1] < 3
        ):
            return [value] * n

        if is_shape_points(value):
            return [tuple(value)] * n

        raise ValueError(f"{value} is not a know shape.")


def is_shape_points(obj: Any) -> bool:
    """
    Return True if obj is like Sequence[tuple[float, float]]
    """

    def is_numeric(obj) -> bool:
        """
        Return True if obj is a python or numpy float or integer
        """
        return isinstance(obj, (float, int, np.floating, np.integer))

    if not iter(obj):
        return False
    try:
        return all(is_numeric(a) and is_numeric(b) for a, b in obj)
    except TypeError:
        return False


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
        root = None
        if nodes and nodes[0].name == "col":
            match nodes[0].kwargs.get("names"):
                case [str() as column]:
                    root = column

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


def has_groups(data: DataFrame) -> bool:
    """
    Check if data is grouped

    Parameters
    ----------
    data :
        Data

    Returns
    -------
    out : bool
        If True, the data has groups.
    """
    # If any row in the group column is equal to NO_GROUP, then
    # the data all of them are and the data has no groups
    group = frame.as_series(data["group"])
    assert group is not None
    return group.item(0) != NO_GROUP
