from __future__ import annotations

from typing import TYPE_CHECKING

from mizani.utils import min_max

from .. import _frame as frame
from ..doctools import document
from .contours import (
    contour_breaks,
    contour_lines,
    drop_duplicate_xy,
    estimate_grid_angle,
    rotate_xy,
    xyz_to_grid,
)
from .stat import stat

if TYPE_CHECKING:
    from narwhals import Implementation

    from plotnine._frame import DataFrame
    from plotnine.iapi import pos_scales
    from plotnine.typing import FloatArray


@document
class stat_contour(stat):
    """
    Contour lines for a gridded surface

    {usage}

    The `x` and `y` values must form a grid with one `z` value per
    coordinate. When `z` is missing, cells that touch it are not contoured.

    Parameters
    ----------
    {common_parameters}
    bins :
        Number of contour bands. Takes precedence over `binwidth`.
    binwidth :
        Distance between adjacent contour values.
    breaks :
        Explicit contour values, sorted and deduplicated, or a function that
        receives the `z` range and distance between contours. Explicit
        values override `bins` and `binwidth`. A function uses the distance
        selected by `bins` or `binwidth`, or one tenth of the range when
        neither is set. By default, values are selected for ten bands.

    See Also
    --------
    plotnine.geom_contour : The default `geom` for this `stat`.
    """

    _aesthetics_doc = """
    {aesthetics_table}

    **Options for computed aesthetics**

    ```python
    "level"   # height of the contour
    "nlevel"  # height of the contour, scaled to a maximum of 1
    "piece"   # numeric id of a contour in a given group
    ```
    """
    REQUIRED_AES = {"x", "y", "z"}
    DEFAULT_PARAMS = {
        "geom": "contour",
        "bins": None,
        "binwidth": None,
        "breaks": None,
    }
    CREATES = {"level", "nlevel", "piece"}
    DROPPED_AES = ["z", "weight"]

    def setup_params(self, data: DataFrame) -> None:
        # Use one surface range for the full layer so facet panels share
        # comparable contour heights.
        self.params["z_range"] = min_max(
            frame.to_numpy(data["z"]), na_rm=True, finite=True
        )

    def setup_data(self, data: DataFrame) -> DataFrame:
        return drop_duplicate_xy(data)

    def compute_group(self, data: DataFrame, scales: pos_scales) -> DataFrame:
        params = self.params
        breaks = contour_breaks(
            params["z_range"],
            params["bins"],
            params["binwidth"],
            params["breaks"],
        )

        # Align a rotated grid with the axes before arranging `z` into rows
        # and columns. Restore the original orientation afterwards.
        angle = estimate_grid_angle(
            frame.to_numpy(data["x"]), frame.to_numpy(data["y"])
        )
        x, y = rotate_xy(
            frame.to_numpy(data["x"]), frame.to_numpy(data["y"]), -angle
        )
        data = frame.assign(data, x=x, y=y)

        res = self.compute_contours(
            *xyz_to_grid(data),
            breaks,
            data["group"].item(0),
            backend=data.implementation,
        )
        x, y = rotate_xy(
            frame.to_numpy(res["x"]), frame.to_numpy(res["y"]), angle
        )
        return frame.assign(res, x=x, y=y)

    def compute_contours(
        self,
        x: FloatArray,
        y: FloatArray,
        Z: FloatArray,
        breaks: FloatArray,
        group: object,
        *,
        backend: Implementation | None = None,
    ) -> DataFrame:
        """
        Trace one contour line at every break on an axis-aligned grid

        The input grid must be aligned with the coordinate axes.
        """
        return contour_lines(x, y, Z, breaks, group, backend=backend)
