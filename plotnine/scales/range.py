from __future__ import annotations

import typing

import numpy as np
from mizani.scale import scale_continuous

from .. import _frame as frame
from ..mapping._eval_environment import Categorical

if typing.TYPE_CHECKING:
    from collections.abc import Sequence
    from typing import Any

    from plotnine.typing import AnyArrayLike, FloatArrayLike


class Range:
    """
    Base class for all ranges
    """

    # Holds the range information after training
    range: Any

    def reset(self):
        """
        Reset range
        """
        del self.range

    def train(self, x: Sequence[Any]):
        """
        Train range
        """
        raise NotImplementedError("Not Implemented.")

    def is_empty(self) -> bool:
        """
        Whether there is range information
        """
        return not hasattr(self, "range")


class RangeContinuous(Range):
    """
    Continuous Range
    """

    range: tuple[float, float]

    def train(self, x: FloatArrayLike):
        """
        Train continuous range
        """
        rng = None if self.is_empty() else self.range
        self.range = scale_continuous.train(frame.to_numpy(x), rng)


class RangeDiscrete(Range):
    """
    Discrete Range
    """

    range: Sequence[Any]

    def train(self, x: AnyArrayLike, drop: bool = False, na_rm: bool = False):
        """
        Train discrete range
        """
        rng = None if self.is_empty() else self.range
        self.range = train_discrete(x, rng, drop, na_rm=na_rm)


def train_discrete(
    new_data: Any,
    old: Sequence[Any] | None = None,
    drop: bool = False,
    na_rm: bool = False,
) -> list[Any]:
    """
    Update the limits of a discrete scale

    Parameters
    ----------
    new_data :
        Values to add to the scale.
    old :
        Limits from previous training, if any.
    drop :
        If `True`, skip unused categories in `new_data`. Categories
        already in `old` remain in the limits.
    na_rm :
        If `True`, skip missing values in `new_data`. A missing value
        already in `old` remains in the limits.

    Returns
    -------
    :
        Updated limits in scale order.
    """
    old = [] if old is None else list(old)

    if not len(new_data):
        return old

    # Missing values have no palette entry, so keep them after all levels.
    n_old = len(old)
    old = [v for v in old if not frame.is_missing_scalar(v)]
    had_na = len(old) != n_old
    old_set = set(old)
    if (cat := Categorical.make(new_data)) is not None:
        categories = list(cat.categories.levels)
        has_na = bool(frame.is_missing(cat.series).any())
        if drop:
            present = set(cat.values())
            new = [c for c in categories if c in present]
        else:
            new = categories

        all_set = old_set | set(new)
        cat_set = set(categories)
        ordered_cats = categories + [c for c in old if c not in cat_set]
        limits = [c for c in ordered_cats if c in all_set]
    else:
        s = frame.as_series(new_data)
        values = frame.to_numpy(s) if s is not None else new_data
        if not isinstance(values, np.ndarray):
            arr = np.empty(len(values), dtype=object)
            arr[:] = list(values)
            values = arr

        if values.dtype.kind not in "ObUS":
            raise TypeError("Continuous value supplied to discrete scale")

        nan_bool_idx = frame.numpy_missing_mask(values)
        has_na = bool(nan_bool_idx.any())
        values = values[~nan_bool_idx]

        try:
            new = list(np.unique(values))
        except TypeError:
            new = frame.multitype_sort(list(set(values)))

        limits = old + [i for i in new if (i not in old_set)]

    if had_na or (has_na and not na_rm):
        limits.append(np.nan)
    return limits
