from __future__ import annotations

from typing import TYPE_CHECKING
from warnings import warn

import narwhals as nw

from .. import _frame as frame
from .._utils import remove_missing
from ..doctools import document
from ..exceptions import PlotnineWarning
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

    def setup_data(self, data: DataFrame) -> DataFrame:
        return drop_duplicate_xy(data)

    def _handle_na(self, data: DataFrame) -> DataFrame:
        # Keep the coordinates of masked heights. Otherwise a whole missing
        # row or column disappears when xyz_to_grid reconstructs the axes.
        na_rm = self.params["na_rm"]
        data = remove_missing(
            data,
            na_rm=na_rm,
            vars=["x", "y"],
            name=self.__class__.__name__,
            finite=True,
        )

        # ContourPy masks non-finite z values. Only finite heights contribute
        # to the shared range across panels.
        z = data["z"]
        heights = z.filter(frame.is_finite(z))
        if len(heights) < len(z) and not na_rm:
            warn(
                f"{self.__class__.__name__} : Masked {len(z) - len(heights)} "
                "non-finite z values.",
                PlotnineWarning,
            )
        if not len(heights):
            return data[:0]

        # Skip entirely masked surfaces, keeping every grid point in the
        # other groups, including those in the same panel.
        if len(heights) < len(z):
            data = data.filter(
                nw.col("z").is_finite().any().over("PANEL", "group")
            )

        self.params["z_range"] = (heights.min(), heights.max())
        return data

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
