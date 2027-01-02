from __future__ import annotations

from typing import TYPE_CHECKING, cast
from warnings import warn

import narwhals as nw
import numpy as np
from mizani.utils import min_max

from .. import _frame as frame
from .._utils import is_scalar
from ..doctools import document
from ..exceptions import PlotnineError
from .contours import contour_breaks, contour_lines, xyz_to_grid
from .density import kde, setup_kde_params
from .stat import restore_constant_columns, stat

if TYPE_CHECKING:
    from narwhals import Implementation

    from plotnine._frame import DataFrame
    from plotnine.facets.layout import Layout
    from plotnine.iapi import pos_scales
    from plotnine.mapping._eval_environment import Categories
    from plotnine.typing import FloatArray, FloatArrayLike

# Do not restore columns created during density estimation after
# contouring. Most vary within a group and are excluded automatically,
# but `n` is constant and would otherwise leak into contour output.
_DENSITY_PHASE_COLUMNS = frozenset({"z", "density", "ndensity", "count", "n"})


@document
class stat_density_2d(stat):
    """
    A two-dimensional kernel density estimate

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
    levels :
        Deprecated and scheduled for removal in a future version. Use `bins`
        to set the number of bands or `breaks` to set contour values
        directly. Explicit `bins` or `breaks` takes precedence.
    package :
        Density estimator to use. With the default `"statsmodels"`,
        plotnine evaluates a Gaussian kernel directly for continuous
        variables, using one bandwidth per variable. Categorical variables,
        cross-validated bandwidths and other specialised options require
        statsmodels.
    kde_params :
        Keyword arguments for the density estimator. For the default
        estimator and continuous variables, `bw` can be
        `"normal_reference"`, a shared bandwidth or one bandwidth
        per variable. Bandwidths must be finite and positive.

    See Also
    --------
    plotnine.geom_density_2d : The default `geom` for this `stat`.
    statsmodels.nonparametric.kernel_density.KDEMultivariate
    scipy.stats.gaussian_kde
    sklearn.neighbors.KernelDensity
    """

    _aesthetics_doc = """
    {aesthetics_table}

    **Options for computed aesthetics**

    ```python
    "density"   # computed density at a point
    "ndensity"  # density, scaled to a maximum of 1
    "count"     # density scaled by the number of observations
    "n"         # number of observations in the group
    "level"     # height of the contour
    "nlevel"    # height of the contour, scaled to a maximum of 1
    "piece"     # identifier for one disconnected contour
    ```

    Without contouring, the output contains `density`, `ndensity`, `count`
    and `n`. With contouring, it contains `level`, `nlevel` and `piece`.
    """
    REQUIRED_AES = {"x", "y"}
    DEFAULT_PARAMS = {
        "geom": "density_2d",
        "contour": True,
        "contour_var": "density",
        "bins": None,
        "binwidth": None,
        "breaks": None,
        "package": "statsmodels",
        "kde_params": None,
        "n": 64,
        "levels": None,
    }
    CREATES = {"y", "density", "ndensity", "count", "n"}
    DROPPED_AES = ["density", "ndensity", "count"]

    def _setup_aesthetics(
        self, data: DataFrame, categories: dict[str, Categories]
    ) -> None:
        setup_kde_params(self.params, data, categories)

    def setup_params(self, data: DataFrame) -> None:
        params = self.params

        if params["levels"] is not None:
            msg = (
                "stat_density_2d: `levels` is deprecated and will be "
                "removed in a future version. Use `bins` for a number of "
                "contour bands, or `breaks` for the contour values "
                "themselves."
            )
            # `bins` and `breaks` are explicit replacements for `levels`.
            # Preserve them and report which parameter took precedence.
            explicit = [
                name for name in ("bins", "breaks") if params[name] is not None
            ]
            if explicit:
                named = " and ".join(f"`{name}`" for name in explicit)
                msg += f" `levels` is ignored here, in favour of {named}."
            elif is_scalar(params["levels"]):
                params["bins"] = params["levels"]
            else:
                params["breaks"] = params["levels"]

            warn(msg, FutureWarning)

        if params["contour_var"] not in ("density", "ndensity", "count"):
            raise PlotnineError(
                "`contour_var` must be one of 'density', 'ndensity' or "
                f"'count'; got {params['contour_var']!r}."
            )

    def compute_group(self, data: DataFrame, scales: pos_scales) -> DataFrame:
        params = self.params
        package = params["package"]
        kde_params = params["kde_params"]

        group = data["group"].item(0)
        range_x = scales.x.dimension()
        range_y = scales.y.dimension()
        _x = np.linspace(range_x[0], range_x[1], params["n"])
        _y = np.linspace(range_y[0], range_y[1], params["n"])

        # The grid must have a "similar" shape (n, p) to the var_data
        X, Y = np.meshgrid(_x, _y)
        x = cast("FloatArrayLike", frame.to_numpy(data["x"]))
        y = cast("FloatArrayLike", frame.to_numpy(data["y"]))
        var_data = np.array([x, y]).T
        grid = np.array([X.flatten(), Y.flatten()]).T
        density = kde(var_data, grid, package, **kde_params)

        n_obs = len(data)
        return frame.new(
            {
                "x": X.flatten(),
                "y": Y.flatten(),
                "density": density,
                "ndensity": density / np.nanmax(density),
                "count": n_obs * density,
                "n": n_obs,
                "group": group,
                "level": 1,
                "piece": 1,
            },
            backend=data.implementation,
        )

    def compute_layer(self, data: DataFrame, layout: Layout) -> DataFrame:
        # Estimate every density before selecting breaks so the complete
        # layer, including all facet panels, shares contour heights.
        params = self.params
        data = super().compute_layer(data, layout)
        if not params["contour"] or not len(data):
            return data

        data = data.with_columns(z=nw.col(params["contour_var"]))
        breaks = contour_breaks(
            min_max(frame.to_numpy(data["z"]), na_rm=True, finite=True),
            params["bins"],
            params["binwidth"],
            params["breaks"],
        )
        return frame.group_apply(
            data, ["PANEL", "group"], self._contour_group, breaks
        )

    def _contour_group(self, data: DataFrame, breaks: FloatArray) -> DataFrame:
        """
        Contour one panel group and restore its original constant columns
        """
        res = self.compute_contours(
            *xyz_to_grid(data),
            breaks,
            data["group"].item(0),
            backend=data.implementation,
        )

        # Contouring follows panel computation. Restore original constant
        # columns, but exclude columns created during density estimation.
        return restore_constant_columns(
            res,
            data.drop(*_DENSITY_PHASE_COLUMNS, strict=False),
        )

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
        """
        return contour_lines(x, y, Z, breaks, group, backend=backend)
