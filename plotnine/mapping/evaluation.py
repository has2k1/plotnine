from __future__ import annotations

import datetime
import numbers
from typing import TYPE_CHECKING, Any

import narwhals as nw
import numpy as np

from .._utils import frame
from .._utils.frame import is_native_series, native_io
from ..exceptions import PlotnineError
from ._asis import I, is_asis
from ._eval_environment import Categorical, Categories, factor, reorder
from ._expression import eval_narwhals, eval_string

if TYPE_CHECKING:
    from collections.abc import Mapping

    from plotnine._utils.frame import DataFrame

    from . import aes
    from ._env import Environment


__all__ = ("after_stat", "after_scale", "stage")


EVAL_ENVIRONMENT = {"factor": factor, "reorder": reorder, "I": I}


class stage:
    """
    Stage allows you evaluating mapping at more than one stage

    You can evaluate an expression of a variable in a dataframe, and
    later evaluate an expression that modifies the values mapped to
    the scale.

    Parameters
    ----------
    start : str | array_like | scalar
        Aesthetic expression using primary variables from the layer
        data.
    after_stat : str
        Aesthetic expression using variables calculated by the stat.
    after_scale : str
        Aesthetic expression using aesthetics of the layer.
    """

    def __init__(self, start=None, after_stat=None, after_scale=None):
        self.start = start
        self.after_stat = after_stat
        self.after_scale = after_scale

    def __repr__(self):
        """
        Repr for staged mapping
        """
        # Shorter representation when the mapping happens at a
        # single stage
        if self.after_stat is None and self.after_scale is None:
            return f"{repr(self.start)}"
        if self.start is None and self.after_scale is None:
            return f"after_stat({repr(self.after_stat)})"
        if self.start is None and self.after_stat is None:
            return f"after_scale({repr(self.after_scale)})"
        return (
            f"stage(start={repr(self.start)}, "
            f"after_stat={repr(self.after_stat)}, "
            f"after_scale={repr(self.after_scale)})"
        )


def after_stat(x):
    """
    Evaluate mapping after statistic has been calculated

    Parameters
    ----------
    x : str
        An expression

    See Also
    --------
    plotnine.after_scale
    plotnine.stage
    """
    return stage(after_stat=x)


def after_scale(x):
    """
    Evaluate mapping after variable has been mapped to the scale

    This gives the user a chance to alter the value of a variable
    in the final units of the scale e.g. the rgb hex color.

    Parameters
    ----------
    x : str
        An expression

    See Also
    --------
    plotnine.after_stat
    plotnine.stage
    """
    return stage(after_scale=x)


@native_io
def evaluate(
    aesthetics: aes | dict[str, Any], data: DataFrame, env: Environment
) -> DataFrame:
    """
    Evaluate aesthetics

    See `evaluate_aesthetics` for the details.
    """
    return evaluate_aesthetics(aesthetics, data, env)[0]


def evaluate_aesthetics(
    aesthetics: aes | dict[str, Any],
    data: DataFrame,
    env: Environment,
    sources: Mapping[str, Categories] | None = None,
) -> tuple[DataFrame, set[str], dict[str, Categories]]:
    """
    Evaluate aesthetics

    Parameters
    ----------
    aesthetics :
        Aesthetics to evaluate. They must be of the form {name: expr}.
        An expression can be a column name, a narwhals expression,
        a string with a python expression, a sequence of values or a
        single value.
    data :
        Dataframe whose columns are/may-be variables in the aesthetic
        expressions i.e. it is a namespace with variables.
    env :
        Environment in which the aesthetics are evaluated.
    sources :
        Categories of columns available to direct references after statistics.

    Returns
    -------
    data :
        Dataframe of the form {name: result}, where each column is the
        result from evaluating an expression.
    asis :
        The aesthetics whose values are literal, i.e. they were
        marked with `I()`.
    categories :
        Levels and ordinal status by output aesthetic.

    Notes
    -----
    Each string mapping runs once per evaluation. In `"f(x + 1)"`,
    `f` receives the resulting column in the dataframe's native
    format. In `"f(x.mean())"`, it receives a scalar. If `f` raises
    an exception, evaluation stops and the exception propagates.

    Use `"f(np.asarray(x))"` to pass a NumPy array. To evaluate a
    Narwhals expression, pass it directly, as in `{"y": nw.col("x") + 1}`.

    Examples
    --------
    >>> import pandas as pd
    >>> from plotnine.mapping import Environment
    >>> var1 = 2
    >>> env = Environment.capture()
    >>> df = pd.DataFrame({'x': range(1, 6)})
    >>> aesthetics = {'y': 'x**var1'}
    >>> evaluate_aesthetics(aesthetics, df, env)[0]
        y
    0   1
    1   4
    2   9
    3  16
    4  25
    """
    env = env.with_outer_namespace(EVAL_ENVIRONMENT)

    evaled = {}
    categories: dict[str, Categories] = {}

    # If a column name is not in the data, it is evaluated/transformed
    # in the environment of the call to ggplot
    for ae, col in aesthetics.items():
        if isinstance(col, nw.Expr):
            evaled[ae] = eval_narwhals(col, data, ae)
        elif isinstance(col, str):
            if col in data.columns:
                evaled[ae] = data[col]
                if sources and col in sources:
                    categories[ae] = sources[col]
            else:
                evaled[ae] = eval_string(col, data, env, ae)
        elif is_list_like(col) or is_asis(col):
            n = len(col)
            if len(data) and n != len(data) and n != 1:
                msg = (
                    "Aesthetics must either be length one, "
                    "or the same length as the data"
                )
                raise PlotnineError(msg)
            evaled[ae] = col
        elif is_known_scalar(col) or col is None:
            if not len(evaled):
                col = [col]
            evaled[ae] = col
        else:
            msg = f"Do not know how to deal with aesthetic '{ae}'"
            raise PlotnineError(msg)

    # Literal values are unwrapped
    asis = {ae for ae, value in evaled.items() if is_asis(value)}
    for ae in asis:
        evaled[ae] = evaled[ae].to_numpy()

    for ae, value in evaled.items():
        if ae in categories or ae in asis:
            continue
        if (cat := Categorical.make(value)) is not None:
            evaled[ae] = cat.to_series(data.implementation)
            categories[ae] = cat.categories

    n = len(data) if len(data) and evaled else None
    try:
        result = frame.frame(evaled, backend=data.implementation, n=n)
    except ValueError as e:
        raise PlotnineError(
            "Aesthetics must either be length one, "
            f"or the same length as the data. {e}"
        ) from e
    return result, asis, categories


def is_known_scalar(value):
    """
    Return True if value is a type we expect in a dataframe
    """
    return not np.iterable(value) and isinstance(
        value,
        (
            numbers.Number,
            datetime.date,
            datetime.timedelta,
            np.datetime64,
            np.timedelta64,
        ),
    )


def is_list_like(obj: Any) -> bool:
    """
    Return True if *obj* is a list, tuple, series or array
    """
    if isinstance(
        obj, (list, tuple, range, np.ndarray, nw.Series, Categorical)
    ):
        return True
    return is_native_series(obj) or (
        hasattr(obj, "__len__")
        and hasattr(obj, "dtype")
        and not isinstance(obj, (str, bytes))
    )
