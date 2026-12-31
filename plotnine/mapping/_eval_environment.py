"""
These are functions that can be called by the user inside the aes()
mapping. This is meant to make it easy to transform column-variables
as easily as is possible in ggplot2.

We only implement the most common functions.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

import narwhals as nw
import numpy as np
from numpy.lib.mixins import NDArrayOperatorsMixin

from .. import _frame as frame

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from narwhals import Implementation

__all__ = (
    "factor",
    "reorder",
)


@dataclass(frozen=True)
class Categories:
    """The levels and ordinal status of one evaluated variable"""

    levels: tuple[Any, ...]
    ordered: bool

    @classmethod
    def from_series(cls, s: nw.Series[Any]) -> Categories:
        """Read the categories of a native categorical column"""
        return cls(tuple(frame.levels(s)), frame.is_ordinal(s))


@dataclass(frozen=True, eq=False)
class Categorical(NDArrayOperatorsMixin):
    """A column paired with the categories of its mapping"""

    # Numeric levels are still discrete when a scale inspects the dtype.
    dtype = np.dtype(object)

    series: nw.Series[Any]
    categories: Categories

    @classmethod
    def make(cls, value: Any) -> Categorical | None:
        """Read the categories of the final expression result"""
        if isinstance(value, cls):
            return value
        s = frame.as_series(value)
        if s is not None and frame.is_categorical(s):
            return cls(s, Categories.from_series(s))
        return None

    def __getattr__(self, name: str) -> Any:
        # Series methods in an expression produce their own result.
        if name.startswith("_"):
            raise AttributeError(name)
        return getattr(self.series, name)

    def __len__(self) -> int:
        return len(self.series)

    def values(self) -> list[Any]:
        """Recover the keys for the current rows"""
        return frame.category_values(self.series, self.categories.levels)

    def to_series(self, backend: Implementation) -> nw.Series[Any]:
        """Convert to the layer backend with the original keys"""
        if self.series.implementation == backend:
            return self.series
        return frame.categorical(
            self.values(),
            self.categories.levels,
            ordered=self.categories.ordered,
            backend=backend,
        )

    def __array_ufunc__(
        self, ufunc: np.ufunc, method: str, /, *inputs: Any, **kwargs: Any
    ) -> Any:
        args = [
            np.asarray(x) if isinstance(x, Categorical) else x for x in inputs
        ]
        return getattr(ufunc, method)(*args, **kwargs)

    def __array__(self, dtype: Any = None, copy: Any = None) -> np.ndarray:
        arr = np.empty(len(self), dtype=object)
        arr[:] = self.values()
        return arr if dtype is None else arr.astype(dtype, copy=False)


def factor(
    values: Sequence[Any] | float | str | nw.Series[Any] | Categorical,
    categories: Sequence[Any] | None = None,
    ordered: bool | None = None,
) -> Categorical:
    """
    Turn values into a categorical variable

    Parameters
    ----------
    values :
        Values outside the declared categories become missing.
    categories :
        Levels in display order. By default, keep the levels of a
        categorical input or sort the distinct values of other inputs.
    ordered :
        Set to `True` for an ordinal scale or `False` for a nominal
        scale. By default, keep the ordinal status of a categorical
        input and treat other inputs as nominal.
    """
    if isinstance(values, nw.Expr):
        raise TypeError("factor() needs the values, not an expression")

    if isinstance(values, (int, float, str)):
        values = [values]

    if isinstance(values, Categorical):
        backend = values.series.implementation
        if categories is None:
            categories = values.categories.levels
        if ordered is None:
            ordered = values.categories.ordered
        values = values.values()
    else:
        if (s := frame.as_series(values)) is not None:
            values = s
        backend = frame.backend_of(values)
        if categories is None:
            categories = frame.levels(frame.series(values, backend=backend))
        if ordered is None:
            ordered = s is not None and frame.is_ordinal(s)

    cats = Categories(tuple(categories), ordered)
    series = frame.categorical(
        values, cats.levels, ordered=cats.ordered, backend=backend
    )
    return Categorical(series, cats)


def reorder(
    x: Any, y: Any, fun: Callable[..., Any] = np.median, ascending: bool = True
) -> Categorical:
    """
    Order categories by a summary of another variable

    Adapted from plydata.

    Parameters
    ----------
    x :
        Values to group. Ordered categories retain their ordinal status.
    y :
        Values to summarise within each group.
    fun :
        Summary function for each group. It receives a native series
        when `y` is a series and a NumPy array otherwise.
    ascending :
        Sort the summaries in ascending order when true. In either
        direction, missing summaries come last and ties keep their
        original level order.
    """
    if isinstance(x, nw.Expr) or isinstance(y, nw.Expr):
        raise TypeError("reorder() needs the values, not expressions")

    if len(x) != len(y):
        raise ValueError(f"Lengths are not equal. {len(x)=}, {len(x)=}")

    categorical = Categorical.make(x)
    if categorical is not None:
        xs = categorical.values()
    else:
        s = frame.as_series(x)
        xs = s.to_list() if s is not None else list(x)

    groups: dict[Any, list[int]] = defaultdict(list)
    for i, value in enumerate(xs):
        if not frame.is_missing_scalar(value):
            groups[value].append(i)

    series = frame.as_series(y)
    if series is None:
        ys = np.asarray(y)
        summary = {key: fun(ys[idx]) for key, idx in groups.items()}
    else:
        summary = {
            key: fun(series[idx].to_native()) for key, idx in groups.items()
        }
    if categorical is not None:
        keys = [k for k in categorical.categories.levels if k in summary]
    else:
        keys = sorted(summary, key=frame.group_sort_key)
    valid, missing = [], []
    for key in keys:
        if frame.is_missing_scalar(summary[key]):
            missing.append(key)
        else:
            valid.append(key)
    valid.sort(key=summary.__getitem__, reverse=not ascending)
    return factor(x, valid + missing)
