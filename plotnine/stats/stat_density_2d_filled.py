from __future__ import annotations

from typing import TYPE_CHECKING

from ..doctools import document
from ..mapping.evaluation import after_stat
from .contours import contour_bands
from .stat_density_2d import stat_density_2d

if TYPE_CHECKING:
    from typing import Any

    from narwhals import Implementation

    from plotnine._frame import DataFrame
    from plotnine.typing import FloatArray


@document
class stat_density_2d_filled(stat_density_2d):
    """
    Filled contour bands for a two-dimensional density estimate

    {usage}

    Parameters
    ----------
    {common_parameters}
    contour :
        Whether to contour the two-dimensional density estimate.
    contour_var :
        Computed variable that sets contour heights. Use `density`,
        `ndensity` or `count`.
    n :
        Number of equally spaced points along each axis of the
        `n` by `n` evaluation grid.
    bins :
        Number of contour bands. Takes precedence over `binwidth`.
    binwidth :
        Distance between adjacent contour values.
    breaks :
        Explicit contour values, sorted and deduplicated, or a function that
        receives the range of `contour_var` and distance between contours.
        Explicit values override `bins` and `binwidth`. A function uses the
        distance selected by `bins` or `binwidth`, or one tenth of the range
        when neither is set. By default, values are selected for ten bands.
    package :
        Density estimator to use. With the default `"statsmodels"`,
        plotnine evaluates a Gaussian kernel directly for continuous
        variables, using one bandwidth per variable. Categorical variables,
        cross-validated bandwidths and other specialised options require
        statsmodels.
    kde_params :
        Keyword arguments for the density estimator. For the default
        estimator, `bw` can be `"normal_reference"` or a bandwidth
        for each variable.

    See Also
    --------
    plotnine.stat_density_2d : The same estimate, contoured into lines.
    plotnine.geom_density_2d_filled : The default `geom` for this `stat`.
    """

    _aesthetics_doc = """
    {aesthetics_table}

    **Options for computed aesthetics**

    ```python
    "density"     # computed density at a point
    "ndensity"    # density, scaled to a maximum of 1
    "count"       # density scaled by the number of observations
    "n"           # number of observations at a point
    "level"       # band, an ordered interval such as "(0.005, 0.01]"
    "level_low"   # lower bound of the band
    "level_high"  # upper bound of the band
    "level_mid"   # midpoint between the bounds
    "nlevel"      # upper bound, scaled to a maximum of 1
    "piece"       # one of possibly several polygons making up a band
    "subgroup"    # ring index within a piece; 0 is outer, rest are holes
    ```

    Without contouring, the output contains `density`, `ndensity`, `count`
    and `n`. With contouring, it contains the band level and bounds,
    `nlevel`, `piece` and `subgroup`.
    """
    DEFAULT_AES = {"fill": after_stat("level")}
    DEFAULT_PARAMS = {"geom": "density_2d_filled"}
    CREATES = {
        "y",
        "density",
        "ndensity",
        "count",
        "n",
        "level",
        "level_low",
        "level_high",
        "level_mid",
        "nlevel",
        "piece",
        "subgroup",
    }

    def compute_contours(
        self,
        x: FloatArray,
        y: FloatArray,
        Z: FloatArray,
        breaks: FloatArray,
        group: Any,
        *,
        backend: Implementation | None = None,
    ) -> DataFrame:
        """
        Trace each band between neighbouring breaks on an axis-aligned grid
        """
        return contour_bands(x, y, Z, breaks, group, backend=backend)
