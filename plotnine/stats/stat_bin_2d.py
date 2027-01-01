from __future__ import annotations

import itertools
import types
from typing import TYPE_CHECKING, Any, cast

import numpy as np

from .. import _frame as frame
from .._utils import is_scalar
from ..doctools import document
from ..mapping.evaluation import after_stat
from .binning import cut, fuzzybreaks
from .stat import stat

if TYPE_CHECKING:
    from typing import Protocol

    from plotnine._frame import DataFrame
    from plotnine.iapi import pos_scales

    class _AxisParams(Protocol):
        @property
        def x(self) -> Any: ...

        @property
        def y(self) -> Any: ...


@document
class stat_bin_2d(stat):
    """
    2 Dimensional bin counts

    {usage}

    Parameters
    ----------
    {common_parameters}
    bins : int, default=30
        Number of bins. Overridden by binwidth.
    breaks : array_like | tuple[array_like, array_like] , default=None
        Bin boundaries. This supersedes the `binwidth`, `bins`,
        `center` and `boundary`. It can be an array_like or
        a list of two array_likes to provide distinct breaks for
        the `x` and `y` axes.
    binwidth : float, default=None
        The width of the bins. The default is to use bins that
        cover the range of the data. You should always override this
        value, exploring multiple widths to find the best to illustrate
        the stories in your data.
    drop : bool, default=False
        If `True`{.py}, removes all cells with zero counts.

    See Also
    --------
    plotnine.geom_rect : The default `geom` for this `stat`.
    """

    _aesthetics_doc = """
    {aesthetics_table}

    **Options for computed aesthetics**

    ```python
    "xmin"    # x lower bound for the bin
    "xmax"    # x upper bound for the bin
    "ymin"    # y lower bound for the bin
    "ymax"    # y upper bound for the bin
    "count"   # number of points in bin
    "density" # density of points in bin, scaled to integrate to 1
    ```

    """
    REQUIRED_AES = {"x", "y"}
    DEFAULT_PARAMS = {
        "geom": "rect",
        "bins": 30,
        "breaks": None,
        "binwidth": None,
        "drop": True,
    }
    DEFAULT_AES = {"fill": after_stat("count"), "weight": None}
    CREATES = {"xmin", "xmax", "ymin", "ymax", "count", "density"}
    DROPPED_AES = ["weight"]

    def setup_params(self, data: DataFrame) -> None:
        params = self.params
        params["bins"] = dual_param(params["bins"])
        breaks = params["breaks"]
        # Two edges describe a single bin on both axes.
        if (
            not is_scalar(breaks)
            and len(breaks) == 2
            and all(v is not None and is_scalar(v) for v in breaks)
        ):
            breaks = (breaks, breaks)
        params["breaks"] = dual_param(breaks)
        params["binwidth"] = dual_param(params["binwidth"])

    def compute_group(self, data: DataFrame, scales: pos_scales) -> DataFrame:
        bins = self.params["bins"]
        breaks = self.params["breaks"]
        binwidth = self.params["binwidth"]
        drop = self.params["drop"]

        if "weight" in data.columns:
            weight = np.nan_to_num(frame.to_numpy(data["weight"]))
        else:
            weight = np.ones(len(data))

        # create the cutting parameters
        xbreaks = fuzzybreaks(
            scales.x, breaks=breaks.x, binwidth=binwidth.x, bins=bins.x
        )
        ybreaks = fuzzybreaks(
            scales.y, breaks.y, binwidth=binwidth.y, bins=bins.y
        )

        xbins = cut(frame.to_numpy(data["x"]), xbreaks, include_lowest=True)
        ybins = cut(frame.to_numpy(data["y"]), ybreaks, include_lowest=True)

        # A weighted frequency table, with a cell for every bin
        shape = (len(xbreaks) - 1, len(ybreaks) - 1)
        valid = ~(np.isnan(xbins) | np.isnan(ybins))
        cells = (xbins[valid].astype(int), ybins[valid].astype(int))
        table = np.zeros(shape)
        np.add.at(table, cells, weight[valid])
        total = table.sum()
        widths = _bin_widths(xbreaks)
        heights = _bin_widths(ybreaks)

        # create rectangles
        rects = []
        keys = itertools.product(
            range(len(ybreaks) - 1), range(len(xbreaks) - 1)
        )
        for j, i in keys:
            cval = table[i, j]
            if drop and cval == 0:
                continue
            area = widths[i] * heights[j]
            density = cval / (total * area) if total else 0
            rects.append(
                [
                    xbreaks[i],
                    xbreaks[i + 1],
                    ybreaks[j],
                    ybreaks[j + 1],
                    cval,
                    density,
                ]
            )

        columns = ["xmin", "xmax", "ymin", "ymax", "count", "density"]
        arr = np.array(rects, dtype=float).reshape(-1, len(columns))
        return frame.new(
            {name: arr[:, i] for i, name in enumerate(columns)},
            backend=data.implementation,
        )


stat_bin2d = stat_bin_2d


def _bin_widths(breaks: np.ndarray) -> np.ndarray:
    # Subtract as Python integers to avoid overflow without rounding
    # adjacent large edges to the same float.
    if breaks.dtype.kind in "iu":
        breaks = breaks.astype(object)
    return np.diff(breaks).astype(float)


def dual_param(value: Any) -> _AxisParams:
    """
    Get the parameter value for each axis

    Parameters
    ----------
    value :
        A pair of values in x, y order or a single value for both axes.
        An object with `x` and `y` attributes passes through unchanged
        if it is iterable.
    """
    x = y = value
    if not is_scalar(value):
        if hasattr(value, "x") and hasattr(value, "y"):
            return value
        if len(value) == 2:
            x, y = value[0], value[1]
    return cast("_AxisParams", types.SimpleNamespace(x=x, y=y))
