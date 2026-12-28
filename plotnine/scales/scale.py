from __future__ import annotations

from abc import ABC
from copy import copy, deepcopy
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Generic, cast

import numpy as np

from .. import _frame as frame
from .._utils.registry import Register
from ..exceptions import PlotnineError
from ..mapping._eval_environment import Categorical
from ..mapping.aes import is_position_aes, rename_aesthetics
from ..mapping.evaluation import as_evaluated
from ._runtime_typing import (
    BreaksUserT,
    GuideTypeT,
    LimitsUserT,
    RangeT,
    ScaleLabelsUser,
)

if TYPE_CHECKING:
    from collections.abc import Sequence
    from typing import Any

    from plotnine._frame import DataFrame, Series
    from plotnine.mapping.evaluation import EvaluatedData
    from plotnine.scales.limits import _lim
    from plotnine.typing import ScaledAestheticsName

    from ..iapi import range_view, scale_view


def scale_values(values: Series | Categorical, *, train: bool = False) -> Any:
    """
    Prepare a column for scale training, mapping or transformation

    Parameters
    ----------
    values :
        Column values for the current layer or panel, together with
        their declared categories when available.
    train :
        Set to `True` to retain the levels and order declared by
        a categorical mapping during training.

    Returns
    -------
    :
        For a categorical mapping, training receives the column with
        its declared levels. Palette lookup receives the original keys,
        so numeric keys stay distinct from their string labels.

        A categorical series supplied on its own retains its native
        levels. Other series become NumPy arrays, with durations
        expressed as Python `timedelta` objects.
    """
    if isinstance(values, Categorical):
        return values if train else np.asarray(values)
    if frame.is_categorical(values):
        return values

    arr = frame.to_numpy(values)
    if arr.dtype.kind == "m":
        # mizani expects Python timedeltas, which have microsecond precision.
        if arr.dtype == "m8[ns]":
            arr = arr.astype("m8[us]")
        arr = arr.astype(object)
        # NumPy returns the raw tick count outside the Python duration range.
        if any(isinstance(v, int) for v in arr):
            raise OverflowError("Duration exceeds the Python timedelta range.")
    return arr


@dataclass(kw_only=True)
class scale(
    ABC,
    Generic[RangeT, BreaksUserT, LimitsUserT, GuideTypeT],
    metaclass=Register,
):
    """
    Base class for all scales
    """

    name: str | None = None
    """
    The name of the scale. It is used as the label of the axis or the
    title of the guide. Suitable defaults are chosen depending on
    the type of scale.
    """

    # # major breaks
    breaks: BreaksUserT
    """
    List of major break points. Or a callable that takes a tuple of limits
    and returns a list of breaks. If `True`, automatically calculate the
    breaks.
    """

    limits: LimitsUserT
    """
    Limits of the scale. Most commonly, these are the min & max values
    for the scales. For scales that deal with categoricals, these may be a
    subset or superset of the categories.
    """

    # labels at the breaks
    labels: ScaleLabelsUser = True
    """
    Labels at the `breaks`. Alternatively, a callable that takes an
    array_like of break points as input and returns a list of strings.
    """

    # multiplicative and additive expansion constants
    # fmt: off
    expand: (
        tuple[float, float]
        | tuple[float, float, float, float]
        | None
    ) = None
    # fmt: on

    """
    Multiplicative and additive expansion constants
    that determine how the scale is expanded. If
    specified must be of length 2 or 4. Specifically the
    values are in this order:

    ```
    (mul, add)
    (mul_low, add_low, mul_high, add_high)
    ```

    For example,

    - `(0, 0)` - Do not expand.
    - `(0, 1)` - Expand lower and upper limits by 1 unit.
    - `(1, 0)` - Expand lower and upper limits by 100%.
    - `(0, 0, 0, 0)` - Do not expand, as `(0, 0)`.
    - `(0, 0, 0, 1)` - Expand upper limit by 1 unit.
    - `(0, 1, 0.1, 0)` - Expand lower limit by 1 unit and
      upper limit by 10%.
    - `(0, 0, 0.1, 2)` - Expand upper limit by 10% plus
      2 units.

    If not specified, suitable defaults are chosen.
    """

    # legend or any other guide
    guide: GuideTypeT
    """
    Whether to include a legend
    """

    # What to do with the NA values
    na_value: Any = np.nan
    """
    What value to assign to missing values. Default
    is to assign `np.nan`.
    """

    aesthetics: Sequence[ScaledAestheticsName] = ()
    """
    Aesthetics affected by this scale. These are defined by each scale
    and the user should probably not change them. Have fun.
    """

    _range: RangeT = field(init=False, repr=False)
    _pending_limits: _lim | None = field(
        default=None, init=False, repr=False, compare=False
    )

    # Defined aesthetics for the scale
    _aesthetics: Sequence[ScaledAestheticsName] = field(init=False, repr=False)

    def __post_init__(self):
        breaks = getattr(self, "breaks")

        if (
            np.iterable(breaks)
            and np.iterable(self.labels)
            and len(self.breaks) != len(self.labels)  # type: ignore
        ):
            raise PlotnineError("Breaks and labels have unequal lengths")

        if (
            breaks is None
            and not is_position_aes(self.aesthetics)
            and self.guide is not None
        ):
            self.guide = None  # pyright: ignore

        self.aesthetics = rename_aesthetics(
            self.aesthetics if self.aesthetics else self._aesthetics
        )

    def __radd__(self, other):
        """
        Add this scale to ggplot object
        """
        other.scales.append(copy(self))
        return other

    def map(self, x, limits=None):
        """
        Map every element of x

        The palette should do the real work, this should
        make sure that sensible values are sent and
        return from the palette.
        """
        raise NotImplementedError

    def train(self, x: Any) -> None:
        """
        Train scale

        Parameters
        ----------
        x :
            A column of data to train over
        """
        raise NotImplementedError

    def dimension(self, expand=None, limits=None):
        """
        Get the physical size of the scale.
        """
        raise NotImplementedError

    def expand_limits(
        self,
        limits,  # : ScaleLimits
        expand,  # : tuple[float, float] | tuple[float, float, float, float]
        coord_limits,  # : CoordRange | None
        trans,  # : Trans | type[Trans]
    ) -> range_view:
        """
        Expand the limits of the scale
        """
        raise NotImplementedError

    def transform_df(self, df: DataFrame) -> DataFrame:
        """
        Transform dataframe
        """
        raise NotImplementedError

    def transform(self, x):
        """
        Transform array|series x
        """
        raise NotImplementedError

    def inverse_df(self, df: DataFrame) -> DataFrame:
        """
        Inverse transform dataframe
        """
        raise NotImplementedError

    def inverse(self, x):
        """
        Inverse transform array|series x
        """
        raise NotImplementedError

    def view(
        self,
        limits=None,  # : ScaleLimits | None
        range=None,  # : CoordRange | None = None
    ) -> scale_view:
        """
        Information about the trained scale
        """
        raise NotImplementedError

    def default_expansion(
        self,
        mult: float | tuple[float, float] = 0,
        add: Any | tuple[Any, Any] = 0,
        expand=True,
    ) -> tuple[float, float, float, float]:
        """
        Get default expansion for this scale
        """
        if not expand:
            return (0, 0, 0, 0)

        if not (exp := self.expand):
            m1, m2 = mult if isinstance(mult, (tuple, list)) else (mult, mult)
            a1, a2 = cast(
                "tuple[float, float]",
                (add if isinstance(add, (tuple, list)) else (add, add)),
            )
            exp = (m1, a1, m2, a2)
        elif len(exp) == 2:
            exp = (*exp, *exp)

        return exp

    def clone(self):
        return deepcopy(self)

    def reset(self):
        """
        Set the range of the scale to None.

        i.e Forget all the training
        """
        self._range.reset()

    def is_empty(self) -> bool:
        """
        Whether the scale has size information
        """
        if not hasattr(self, "_range"):
            return True
        return self._range.is_empty() and self.limits is None

    @property
    def final_limits(self) -> Any:
        raise NotImplementedError

    def train_df(self, df: DataFrame | EvaluatedData) -> None:
        """
        Extend the scale's range with values from matching columns

        Parameters
        ----------
        df :
            Evaluated layer data or a standalone frame. Only columns
            covered by this scale contribute. Literal aesthetics are
            skipped and categorical inputs retain their declared levels.
        """
        data = as_evaluated(df)
        for ae in sorted(data.scale_columns(self.aesthetics)):
            self.train(scale_values(data.column(ae), train=True))

    def map_df(self, df: DataFrame | EvaluatedData) -> DataFrame:
        """
        Map the non-literal aesthetics covered by this scale

        Parameters
        ----------
        df :
            Evaluated layer data or a standalone frame. For evaluated
            data, the scale replaces the mapped columns and consumes
            their input categories.

        Returns
        -------
        :
            The resulting frame in the original row order. Columns
            outside this scale and literal values remain unchanged.
        """
        data = as_evaluated(df)
        if len(data.frame):
            data.set_mapped(
                {
                    ae: self.map(scale_values(data.column(ae)))
                    for ae in sorted(data.scale_columns(self.aesthetics))
                }
            )
        return data.frame

    def get_labels(self, breaks=None) -> Sequence[str]:
        """
        Get labels, calculating them if required
        """
        raise NotImplementedError

    def get_breaks(self, limits=None):
        """
        Get Breaks
        """
        raise NotImplementedError

    def get_bounded_breaks(self, limits=None):
        """
        Return Breaks that are within the limits
        """
        raise NotImplementedError
