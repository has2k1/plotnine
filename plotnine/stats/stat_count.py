from __future__ import annotations

from typing import TYPE_CHECKING

import narwhals as nw
import numpy as np

from .. import _frame as frame
from .._utils import resolution
from ..doctools import document
from ..exceptions import PlotnineError
from ..mapping.evaluation import after_stat
from .stat import stat

if TYPE_CHECKING:
    from plotnine._frame import DataFrame
    from plotnine.iapi import pos_scales


@document
class stat_count(stat):
    """
    Counts the number of cases at each x position

    {usage}

    Parameters
    ----------
    {common_parameters}
    width : float, default=None
        Bar width. If None, set to 90% of the resolution of the data.

    See Also
    --------
    plotnine.geom_histogram : The default `geom` for this `stat`.
    plotnine.stat_bin
    """

    _aesthetics_doc = """
    {aesthetics_table}

    **Options for computed aesthetics**

    ```python
    "count"  # Number of observations at a position
    "prop"   # Ratio of points in the panel at a position
    ```

    """

    REQUIRED_AES = {"x"}
    DEFAULT_PARAMS = {
        "geom": "histogram",
        "position": "stack",
        "width": None,
    }
    DEFAULT_AES = {"y": after_stat("count")}
    CREATES = {"count", "prop"}
    DROPPED_AES = ["weight"]

    def setup_params(self, data: DataFrame) -> None:
        if self.params["width"] is None:
            self.params["width"] = resolution(data["x"], False) * 0.9

    def compute_group(self, data: DataFrame, scales: pos_scales) -> DataFrame:
        if ("y" in data.columns) or ("y" in self.params):
            msg = "stat_count() must not be used with a y aesthetic"
            raise PlotnineError(msg)

        data = ensure_weights(data)
        width = self.params["width"]
        count = frame.sort(
            data.group_by("x").agg(nw.col("weight").sum().alias("count")), "x"
        )
        counts = frame.to_numpy(count["count"])
        return frame.assign(
            count,
            prop=counts / np.abs(counts).sum(),
            width=width,
        ).select("count", "prop", "x", "width")


def ensure_weights(data: DataFrame) -> DataFrame:
    """
    Give each observation a weight of one when the weight column is absent

    In a numeric `weight` column, nulls and NaNs contribute zero.
    """
    if "weight" not in data.columns:
        return data.with_columns(weight=nw.lit(1))

    weight = data["weight"]
    if not weight.dtype.is_numeric():
        return data
    if weight.dtype.is_float():
        weight = weight.fill_nan(0)
    return data.with_columns(weight=weight.fill_null(0))
