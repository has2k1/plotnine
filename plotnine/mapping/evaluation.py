from __future__ import annotations

import datetime
import numbers
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

import narwhals as nw
import numpy as np

from .. import _frame as frame
from ..exceptions import PlotnineError
from ._asis import I, is_asis
from ._eval_environment import Categorical, Categories, factor, reorder
from ._expression import eval_narwhals, eval_string, root_column

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Mapping

    from plotnine._frame import DataFrame, Series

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


@dataclass
class EvaluatedData:
    """
    The data and mapping metadata for one layer in a plot build

    The same instance holds the layer's data throughout the build.
    Replacing an aesthetic updates its values, categories and literal
    status together.
    """

    frame: DataFrame
    """
    The layer's current eager Narwhals dataframe

    Before evaluation, expressions refer to source columns. After
    evaluation, columns have aesthetic names. Statistics and geoms
    can add further columns as the build proceeds.
    """

    categories: dict[str, Categories] = field(default_factory=dict)
    """
    Declared levels and ordinal status by column name

    Facet margins can add source levels such as `"(all)"`. After
    evaluation, each categorical aesthetic has its own entry, even
    when two aesthetics use the same source column. Mapping a column
    to scale outputs removes its entry.
    """

    asis: set[str] = field(default_factory=set)
    """
    Names of aesthetics marked with `I()` that bypass scales

    A literal geom parameter belongs here even before the geom adds
    its column. Literal positions represent fractions of the panel
    until the panel ranges are known.
    """

    def __deepcopy__(self, memo: dict[Any, Any]) -> EvaluatedData:
        """
        Copy the mapping metadata while sharing the current frame

        Parameters
        ----------
        memo :
            Objects already copied during this deep copy.

        Returns
        -------
        :
            A copy with independent `categories` and `asis`. Replacing
            the frame on either instance leaves the other unchanged.
        """
        return EvaluatedData(
            self.frame, self.categories.copy(), self.asis.copy()
        )

    def set_frame(
        self,
        data: DataFrame,
        *,
        replaced: Iterable[str] = (),
        params: Mapping[str, Any] | None = None,
    ) -> None:
        """
        Replace the frame and keep metadata for unchanged aesthetics

        Filtering or reordering rows preserves the metadata of each
        surviving column. Removing a column discards its metadata.

        Parameters
        ----------
        data :
            The complete frame after the operation.
        replaced :
            Columns that now represent different values under the same
            name. For example, group identifiers replace the original
            values of `group`.
        params :
            Aesthetic parameters applied by a stat or geom. Each
            parameter supersedes the previous mapping for its name.
            Values marked with `I()` remain literal.
        """
        retired = set(self.frame.columns).difference(data.columns)
        retired.update(replaced)
        if params:
            retired.update(params)
        for name in retired:
            self.categories.pop(name, None)
        self.asis.difference_update(retired)
        if params:
            self.asis.update(ae for ae, v in params.items() if is_asis(v))
        self.frame = data

    def evaluate(
        self,
        aesthetics: Mapping[str, Any],
        env: Environment,
        params: Mapping[str, Any],
    ) -> None:
        """
        Replace the source columns with the starting aesthetics

        All expressions see the same input frame. The resulting columns
        and their categories use aesthetic names, so two mappings of
        one source column can declare different level orders.

        Parameters
        ----------
        aesthetics :
            Starting expressions or values keyed by aesthetic name.
        env :
            Environment that supplies functions and variables referenced
            by the expressions.
        params :
            Aesthetic parameters supplied to the geom. Those marked
            with `I()` count as literal before the geom adds its defaults.

        Raises
        ------
        PlotnineError
            If a mapping is invalid or its length is incompatible with
            the layer data.
        """
        self.frame, self.asis, self.categories = _evaluate(
            aesthetics, self.frame, env, self.categories
        )
        self.asis.update(ae for ae, value in params.items() if is_asis(value))

    def replace(self, aesthetics: Mapping[str, Any], env: Environment) -> None:
        """
        Add or replace aesthetics calculated after the statistic

        All expressions see the frame as it was before any replacements.
        Each result supplies its own categories and literal status,
        even when its name and storage dtype are unchanged.
        Unaffected columns retain their relative order and metadata.

        Parameters
        ----------
        aesthetics :
            Calculated expressions keyed by output aesthetic. An
            expression can refer to the previous value of its own
            aesthetic, as in `after_stat("size")`.
        env :
            Environment that supplies functions and variables referenced
            by the expressions.

        Raises
        ------
        PlotnineError
            If a mapping is invalid or its length is incompatible with
            the computed data.
        """
        result, asis, categories = _evaluate(
            aesthetics, self.frame, env, self.categories
        )
        keep = [c for c in self.frame.columns if c not in result.columns]
        data = nw.concat([self.frame.select(keep), result], how="horizontal")
        self.set_frame(data, replaced=result.columns)
        self.asis.update(asis)
        self.categories.update(categories)

    def transform(
        self,
        func: Callable[[DataFrame], DataFrame],
        names: Iterable[str] | None = None,
    ) -> None:
        """
        Apply a scale transformation to selected non-literal columns

        Literal and unselected columns keep their values and positions.
        The transformation leaves mapping metadata unchanged.

        Parameters
        ----------
        func :
            Forward or inverse transformation. It receives the selected
            columns and must return the same columns in the same order
            with one result per input row.
        names :
            Columns to consider. By default, consider every column.
            Missing names and literal aesthetics are skipped.
        """
        if names is None and not self.asis:
            self.frame = func(self.frame)
            return

        columns = self.scale_columns(
            self.frame.columns if names is None else names
        )
        if columns:
            result = func(self.frame.select(columns))
            self.frame = self.frame.with_columns(result[c] for c in columns)

    def scale_columns(self, names: Iterable[str]) -> list[str]:
        """
        Select the requested aesthetics that participate in scaling

        Parameters
        ----------
        names :
            Candidate aesthetic names in the desired order.

        Returns
        -------
        :
            Names present in the frame and absent from `asis`, in the
            order supplied.
        """
        available = set(self.frame.columns) - self.asis
        return [name for name in names if name in available]

    def column(
        self, name: str, mask: np.ndarray | None = None
    ) -> Series | Categorical:
        """
        Select column values with their declared categories

        Parameters
        ----------
        name :
            Name of a column in the current frame.
        mask :
            One flag per row. Keep rows marked `True` in their original
            order. By default, keep all rows.

        Returns
        -------
        :
            The selected values with all declared levels in their
            original order, including levels absent from the selected
            panel. For a column without declared categories, the result
            contains just the selected values.
        """
        values = self.frame[name]
        if mask is not None and not mask.all():
            values = values.filter(
                frame.series(mask, backend=self.frame.implementation)
            )
        if name in self.categories:
            return Categorical(values, self.categories[name])
        return values

    def set_mapped(self, mapped: dict[str, Any]) -> None:
        """
        Replace input values with scale outputs

        Only the mapped columns lose their input categories. For
        example, a second position pass sees the numeric positions
        produced by the first pass. The trained scale retains its
        limits and labels.

        Parameters
        ----------
        mapped :
            Scale outputs keyed by aesthetic name, with values in the
            row order of the current frame.
        """
        self.frame = frame.assign(self.frame, **mapped)
        for name in mapped:
            self.categories.pop(name, None)


def as_evaluated(data: DataFrame | EvaluatedData) -> EvaluatedData:
    """
    Prepare layer data or a standalone frame for scaling

    Parameters
    ----------
    data :
        The layer's evaluated data or a standalone eager frame.

    Returns
    -------
    :
        The same instance for evaluated data, so a scale's changes
        remain visible to the layer. A standalone frame is shared with
        a new instance that starts with empty `categories` and `asis`.
    """
    return data if isinstance(data, EvaluatedData) else EvaluatedData(data)


def evaluate(
    aesthetics: aes | dict[str, Any], data: DataFrame, env: Environment
) -> DataFrame:
    """
    Evaluate aesthetic expressions against a common input frame

    Parameters
    ----------
    aesthetics :
        Mappings of the form `{name: expr}`. Each expression can be a
        column name, a Narwhals expression, a string containing a Python
        expression, a sequence of values or a single value.
    data :
        Eager Narwhals dataframe whose columns are available to the
        aesthetic expressions.
    env :
        Environment in which the aesthetics are evaluated.

    Returns
    -------
    data :
        Eager Narwhals dataframe with one column per evaluated aesthetic.

    Raises
    ------
    PlotnineError
        If a mapping is invalid or its length is incompatible with the
        input data.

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
    >>> import narwhals as nw
    >>> import pandas as pd
    >>> from plotnine.mapping import Environment
    >>> var1 = 2
    >>> env = Environment.capture()
    >>> df = pd.DataFrame({'x': range(1, 6)})
    >>> df = nw.from_native(df, eager_only=True)
    >>> aesthetics = {'y': 'x**var1'}
    >>> evaluate(aesthetics, df, env).to_native()
        y
    0   1
    1   4
    2   9
    3  16
    4  25
    """
    return _evaluate(aesthetics, data, env)[0]


def _evaluate(
    aesthetics: Mapping[str, Any],
    data: DataFrame,
    env: Environment,
    sources: Mapping[str, Categories] | None = None,
) -> tuple[DataFrame, set[str], dict[str, Categories]]:
    """
    Evaluate a set of mappings and collect metadata by output name

    Parameters
    ----------
    aesthetics :
        Aesthetic names paired with column names, expressions, sequences
        or single values. Each expression sees the same input columns.
    data :
        Frame that supplies the source columns and determines the
        backend of the result.
    env :
        Environment that supplies caller variables and functions for
        string expressions.
    sources :
        Declared categories by input column. Direct mappings inherit
        these categories. Expressions using `factor` or `reorder` can
        use the original keys to define their own levels.

    Returns
    -------
    result :
        One column per aesthetic, in mapping order. Single values
        expand to the number of rows in the input when it has rows.
    asis :
        Names of results marked with `I()`. The corresponding columns
        contain the unwrapped values.
    categories :
        Levels and ordinal status of each categorical result, keyed by
        aesthetic name.

    Raises
    ------
    PlotnineError
        If a mapping is invalid or the results cannot be combined into
        columns of equal length.
    """
    env = env.with_outer_namespace(EVAL_ENVIRONMENT)

    evaled = {}
    categories: dict[str, Categories] = {}

    # If a column name is not in the data, it is evaluated/transformed
    # in the environment of the call to ggplot
    for ae, col in aesthetics.items():
        if isinstance(col, nw.Expr):
            evaled[ae] = eval_narwhals(col, data, ae)
            if sources:
                source = root_column(col, direct_only=True)
                if source is not None and source in sources:
                    categories[ae] = sources[source]
        elif isinstance(col, str):
            if col in data.columns:
                evaled[ae] = data[col]
                if sources and col in sources:
                    categories[ae] = sources[col]
            else:
                evaled[ae] = eval_string(col, data, env, ae, sources)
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
        result = frame.new(evaled, backend=data.implementation, n=n)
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
    if isinstance(obj, (list, tuple, range, np.ndarray, Categorical)):
        return True
    return frame.as_series(obj) is not None or (
        hasattr(obj, "__len__")
        and hasattr(obj, "dtype")
        and not isinstance(obj, (str, bytes))
    )
