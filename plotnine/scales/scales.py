from __future__ import annotations

import itertools
import typing
from collections.abc import Mapping
from contextlib import suppress
from typing import cast
from warnings import warn

import numpy as np

from .. import _frame as frame
from .._utils import array_kind
from .._utils.registry import Registry
from ..exceptions import PlotnineError, PlotnineWarning
from ..mapping._eval_environment import Categorical
from ..mapping.aes import aes_to_scale
from ..mapping.evaluation import as_evaluated
from .scale import scale, scale_values
from .scale_hatch import _CONTINUOUS_HATCH_ERROR

if typing.TYPE_CHECKING:
    from collections.abc import Iterable, Sequence
    from typing import Any

    from plotnine._frame import DataFrame
    from plotnine.mapping.evaluation import EvaluatedData
    from plotnine.scales.scale_xy import ScaleX, ScaleY
    from plotnine.typing import ScaledAestheticsName


_TPL_DUPLICATE_SCALE = """\
Scale for '{0}' is already present.
Adding another scale for '{0}',
which will replace the existing scale.
"""


class Scales(list[scale]):
    """
    List of scales

    This class has methods the simplify the handling of
    the ggplot object scales
    """

    def append(self, sc: scale):
        """
        Add / Update scale

        Removes any previous scales that cover the same aesthetics
        """
        ae = sc.aesthetics[0]
        cover_ae = self.find(ae)
        if any(cover_ae):
            warn(_TPL_DUPLICATE_SCALE.format(ae), PlotnineWarning)
            idx = cover_ae.index(True)
            self.pop(idx)
        # super() does not work well with reloads
        list.append(self, sc)

    def find(self, aesthetic: ScaledAestheticsName | str) -> list[bool]:
        """
        Find scales for given aesthetic

        Returns a list[bool] each scale if it covers the aesthetic
        """
        return [aesthetic in s.aesthetics for s in self]

    def input(self):
        """
        Return a list of all the aesthetics covered by the scales
        """
        lst = [s.aesthetics for s in self]
        return list(itertools.chain(*lst))

    def get_scales(
        self, aesthetic: ScaledAestheticsName | str
    ) -> scale | None:
        """
        Return the scale for the aesthetic or None if there isn't one

        These are the scales specified by the user e.g
            `ggplot() + scale_x_continuous()`
        or those added by default during the plot building
        process
        """
        bool_lst = self.find(aesthetic)
        try:
            idx = bool_lst.index(True)
            return self[idx]
        except ValueError:
            return None

    @property
    def x(self) -> ScaleX | None:
        """
        Return x scale
        """
        return cast("ScaleX | None", self.get_scales("x"))

    @property
    def y(self) -> ScaleY | None:
        """
        Return y scale
        """
        return cast("ScaleY| None", self.get_scales("y"))

    @property
    def axis_positions(self) -> tuple[str, str]:
        """
        The sides the x and y axes occupy, as `(x_side, y_side)`
        """
        # scales.x / scales.y can be None here if "missing" scales
        # have not yet been added.
        x_side = "bottom" if self.x is None else self.x.position
        y_side = "left" if self.y is None else self.y.position
        return x_side, y_side

    def non_position_scales(self) -> Scales:
        """
        Return a list of any non-position scales
        """
        l = [
            s
            for s in self
            if "x" not in s.aesthetics and "y" not in s.aesthetics
        ]
        return Scales(l)

    def position_scales(self) -> Scales:
        """
        Return a list of the position scales that are present
        """
        l = [s for s in self if ("x" in s.aesthetics) or ("y" in s.aesthetics)]
        return Scales(l)

    def train(
        self,
        data: DataFrame | EvaluatedData,
        vars: Sequence[str],
        idx: Any,
    ) -> None:
        """
        Train each scale on the rows assigned to it

        Each subset retains the column's declared levels and ordering.
        Literal aesthetics do not contribute to the trained ranges.

        Parameters
        ----------
        data :
            Evaluated layer data or a standalone frame.
        vars :
            Aesthetics that share a scale, such as `x`, `xmin` and `xmax`.
        idx :
            Scale number for each row, starting at 1.
        """
        evaluated = as_evaluated(data)
        idx = np.asarray(idx)
        for col in evaluated.scale_columns(vars):
            for i, sc in enumerate(self, start=1):
                subset = evaluated.column(col, i == idx)
                sc.train(scale_values(subset, train=True))

    def map(
        self,
        data: DataFrame | EvaluatedData,
        vars: Sequence[str],
        idx: Any,
    ) -> DataFrame:
        """
        Map each row using its assigned scale

        All scales must apply to the same aesthetic. Each scale maps
        its own rows using the original category keys.

        Parameters
        ----------
        data :
            Evaluated layer data or a standalone frame. For evaluated
            data, the mapped columns replace their inputs and lose
            their input categories.
        vars :
            Names of the columns to map. Missing and literal columns
            are skipped.
        idx :
            Scale number for each row, starting at 1.

        Returns
        -------
        :
            The frame with mapped values in the original row order.
        """
        evaluated = as_evaluated(data)
        idx = np.asarray(idx)
        mapped = {}
        for col in evaluated.scale_columns(vars):
            parts = []
            for i, sc in enumerate(self, start=1):
                bool_idx = i == idx
                if bool_idx.all():
                    mapped[col] = sc.map(scale_values(evaluated.column(col)))
                    break
                if bool_idx.any():
                    values = scale_values(evaluated.column(col, bool_idx))
                    parts.append((bool_idx, sc.map(values)))

            if parts:
                mapped[col] = _combine(parts, len(evaluated.frame))

        evaluated.set_mapped(mapped)
        return evaluated.frame

    def reset(self):
        """
        Reset all the scales
        """
        for sc in self:
            sc.reset()

    def train_df(
        self, data: DataFrame | EvaluatedData, drop: bool = False
    ) -> None:
        """
        Train all scales on the layer's non-literal aesthetics

        Parameters
        ----------
        data :
            Evaluated layer data or a standalone frame. Each scale
            trains on all rows of the columns it covers.
        drop :
            Ignored. Each scale determines how to treat unused levels.
        """
        evaluated = as_evaluated(data)
        if not len(evaluated.frame):
            return

        for sc in self:
            sc.train_df(evaluated)

    def map_df(self, data: DataFrame | EvaluatedData) -> DataFrame:
        """
        Apply each scale to all rows of its non-literal aesthetics

        Parameters
        ----------
        data :
            Evaluated layer data or a standalone frame. For evaluated
            data, each scale updates the frame and discards the input
            categories of the columns it maps.

        Returns
        -------
        :
            The frame after all scales have been applied, with literal
            and unscaled columns unchanged.
        """
        evaluated = as_evaluated(data)
        for sc in self:
            sc.map_df(evaluated)
        return evaluated.frame

    def transform_df(self, data: DataFrame) -> DataFrame:
        """
        Transform values in a dataframe.

        Returns dataframe
        """
        if (len(data) == 0) or (len(self) == 0):
            return data

        # Each scale transforms the columns it understands
        for sc in self:
            data = sc.transform_df(data)
        return data

    def inverse_df(self, data: DataFrame) -> DataFrame:
        """
        Inveres transform values in a dataframe.
        Returns dataframe
        """
        if (len(data) == 0) or (len(self) == 0):
            return data

        # Each scale transforms the columns it understands
        for sc in self:
            data = sc.inverse_df(data)
        return data

    def add_defaults(
        self, data: DataFrame | EvaluatedData, aesthetics: Iterable[str]
    ) -> None:
        """
        Add missing scales in mapping order, skipping literal aesthetics

        Declared categories determine whether a discrete scale is
        nominal or ordinal, even when the keys are numbers. Existing
        scales take precedence over defaults.

        Parameters
        ----------
        data :
            Evaluated layer data or a standalone frame containing the
            columns used to choose scales.
        aesthetics :
            Aesthetic names or a mapping from aesthetics to column
            names. If a mapped column is absent, use the column named
            after the aesthetic when available.
        """
        evaluated = as_evaluated(data)
        columns = set(evaluated.frame.columns)
        for ae in aesthetics:
            if ae in evaluated.asis:
                continue
            col = aesthetics[ae] if isinstance(aesthetics, Mapping) else ae
            if col not in columns:
                col = ae
            if col not in columns:
                continue

            # A stat can drop a varying hatch before the scale trains.
            if ae == "hatch" and scale_type(evaluated.column(col)) not in (
                "discrete",
                "ordinal",
            ):
                raise PlotnineError(_CONTINUOUS_HATCH_ERROR)

            scale_var = aes_to_scale(ae)
            if self.get_scales(ae) or self.get_scales(scale_var):
                continue

            try:
                sc = make_scale(scale_var, evaluated.column(col))
            except PlotnineError:
                # Skip aesthetics with no scales (e.g. group, order, etc)
                continue
            self.append(sc)

    def add_missing(self, aesthetics):
        """
        Add missing but required scales.

        Parameters
        ----------
        aesthetics : list | tuple
            Aesthetic names. Typically, ('x', 'y').
        """
        # Keep only aesthetics that don't have scales
        aesthetics = set(aesthetics) - set(self.input())

        for ae in aesthetics:
            scale_name = f"scale_{ae}_continuous"
            scale_f = Registry[scale_name]
            self.append(scale_f())


def scale_type(series: Any) -> str:
    """
    Get a suitable scale for the series
    """
    if isinstance(series, Categorical):
        return "ordinal" if series.categories.ordered else "discrete"
    if array_kind.continuous(series):
        stype = "continuous"
    elif array_kind.ordinal(series):
        stype = "ordinal"
    elif array_kind.discrete(series):
        stype = "discrete"
    elif array_kind.datetime(series):
        stype = "datetime"
    elif array_kind.timedelta(series):
        stype = "timedelta"
    else:
        msg = (
            "Don't know how to automatically pick scale for "
            "object of type {}. Defaulting to 'continuous'"
        )
        warn(msg.format(series.dtype), PlotnineWarning)
        stype = "continuous"
    return stype


def make_scale(ae, series, *args, **kwargs):
    """
    Return a proper scale object for the series

    The scale is for the aesthetic ae, and args & kwargs
    are passed on to the scale creating class
    """
    if frame.dtype_kind(series) == "f":
        values = frame.to_numpy(series)
        if len(values) and np.isinf(values).all():
            raise PlotnineError("Cannot create scale for infinite data")

    stype = scale_type(series)

    # filter parameters by scale type
    if stype in ("discrete", "ordinal"):
        with suppress(KeyError):
            del kwargs["trans"]

    scale_name = f"scale_{ae}_{stype}"
    scale_klass = Registry[scale_name]
    return scale_klass(*args, **kwargs)


def _combine(parts: list[tuple[np.ndarray, Any]], n: int) -> np.ndarray:
    """
    Combine values that belong to different rows into an array
    """
    arrays = [(idx, np.asarray(values)) for idx, values in parts]
    if all(arr.ndim == 1 and arr.dtype.kind in "biuf" for _, arr in arrays):
        dtype = np.result_type(*[arr.dtype for _, arr in arrays])
        if sum(len(arr) for _, arr in arrays) == n:
            out = np.empty(n, dtype=dtype)
        else:
            out = np.full(n, np.nan, dtype=np.result_type(dtype, float))
        for idx, arr in arrays:
            out[idx] = arr
    else:
        # e.g. strings or tuples
        out = np.full(n, None, dtype=object)
        for idx, values in parts:
            _values = np.empty(len(values), dtype=object)
            _values[:] = list(values)
            out[idx] = _values
    return out
