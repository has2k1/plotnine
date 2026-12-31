from __future__ import annotations

from contextlib import suppress
from typing import TYPE_CHECKING, cast
from warnings import warn

import numpy as np

from .. import _frame as frame
from ..doctools import document
from ..exceptions import PlotnineError, PlotnineWarning
from ..mapping.evaluation import after_stat
from .stat import stat

if TYPE_CHECKING:
    from typing import Any

    from narwhals import Implementation

    from plotnine._frame import DataFrame, Series
    from plotnine.iapi import pos_scales
    from plotnine.typing import CoordRange, FloatArray, FloatArrayLike


@document
class stat_density(stat):
    """
    Kernel density estimate along the `x` axis

    {usage}

    Parameters
    ----------
    {common_parameters}
    kernel :
        Kernel for density estimation. The default is `"gaussian"`.

        ```python
        "biweight"
        "cosine"
        "cosine2"
        "epanechnikov"
        "gaussian"
        "triangular"
        "triweight"
        "uniform"
        ```
    adjust :
        Multiply the bandwidth by this factor. The default is `1`.
    trim :
        By default (`False`), estimate all densities over the full panel
        range. Set `trim=True` to use each group's range of `x`. The
        resulting grids may differ, which prevents stacking.
    n :
        Number of equally spaced points at which plotnine evaluates
        the kernel density directly. The default is `1024`. This does
        not require statsmodels.
    gridsize :
        Accepted for compatibility and ignored. The default is `None`.
        Use `n` to set the number of evaluation points.
    bw :
        Supply a bandwidth or choose a rule for estimating it.
        The default is `"nrd0"`.

        ```python
        "nrd0"
        "normal_reference"
        "scott"
        "silverman"
        ```

        `nrd0` and `silverman` use the same rule when the interquartile
        range is positive. If it is zero, `nrd0` uses the magnitude of
        the first observation (or 1 if it is zero) to estimate spread,
        while `silverman` uses the standard deviation.
    cut :
        When correcting for finite bounds, extend the evaluation grid
        by this many bandwidths beyond each end of the data range.
        The default is `3`.
    clip :
        Use observations strictly inside this range to determine the
        kernel support and estimate the bandwidth for `normal_reference`,
        `scott` and `silverman`. All observations contribute to the density.
        The default is `(-inf, inf)`.
    bounds :
        Domain of the data. At finite boundaries, reflect the density
        back into the domain to reduce bias near the edges. The default
        is `(-inf, inf)`.

    See Also
    --------
    plotnine.geom_density : The default `geom` for this `stat`.
    """

    _aesthetics_doc = """
    {aesthetics_table}

    **Options for computed aesthetics**

    ```python
    'density'   # density estimate

    'count'     # density * number of points,
                # useful for stacked density plots

    'scaled'    # density estimate, scaled to maximum of 1
    'n'         # Number of observations at a position
    ```


    """
    REQUIRED_AES = {"x"}
    DEFAULT_PARAMS = {
        "geom": "density",
        "position": "stack",
        "kernel": "gaussian",
        "adjust": 1,
        "trim": False,
        "n": 1024,
        "gridsize": None,
        "bw": "nrd0",
        "cut": 3,
        "clip": (-np.inf, np.inf),
        "bounds": (-np.inf, np.inf),
    }
    DEFAULT_AES = {"y": after_stat("density")}
    CREATES = {"density", "count", "scaled", "n"}
    DROPPED_AES = ["weight"]

    def setup_params(self, data: DataFrame) -> None:
        params = self.params
        lookup = {
            "biweight": "biw",
            "cosine": "cos",
            "cosine2": "cos2",
            "epanechnikov": "epa",
            "gaussian": "gau",
            "triangular": "tri",
            "triweight": "triw",
            "uniform": "uni",
        }

        with suppress(KeyError):
            params["kernel"] = lookup[params["kernel"].lower()]

        if params["kernel"] not in lookup.values():
            msg = (
                f"kernel should be one of {lookup.keys()}. "
                f"You may use the abbreviations {lookup.values()}"
            )
            raise PlotnineError(msg)

    def compute_group(self, data: DataFrame, scales: pos_scales) -> DataFrame:
        weight = data["weight"] if "weight" in data.columns else None

        if self.params["trim"]:
            range_x = data["x"].min(), data["x"].max()
        else:
            range_x = scales.x.dimension()

        return compute_density(data["x"], weight, range_x, self.params)


def compute_density(
    x: FloatArrayLike | Series,
    weight: FloatArrayLike | Series | None,
    range: CoordRange | tuple[np.floating, np.floating],
    params: dict[str, Any],
    *,
    backend: Implementation | None = None,
) -> DataFrame:
    """
    Estimate the density of `x` over the requested range

    Use `backend` for the result. If it is `None`, use the library of
    `x` if it is a series, otherwise use the default library.
    """
    from ._kde import KDEUnivariate

    if backend is None:
        backend = frame.backend_of(x)

    x = np.asarray(frame.to_numpy(x), dtype=float)
    not_nan = ~np.isnan(x)
    x = x[not_nan]
    bw = cast("str | float", params["bw"])
    kernel = params["kernel"]
    bounds = params["bounds"]
    has_bounds = not (np.isneginf(bounds[0]) and np.isposinf(bounds[1]))
    n = len(x)

    if n == 0 or (n == 1 and isinstance(bw, str)):
        if n == 1:
            warn(
                "To compute the density of a group with only one "
                "value set the bandwidth manually. e.g `bw=0.1`",
                PlotnineWarning,
            )
        warn(
            "Groups with fewer than 2 data points have been removed.",
            PlotnineWarning,
        )
        return frame.new(backend=backend)

    if weight is not None:
        weight = np.asarray(frame.to_numpy(weight), dtype=float)

    if bw == "nrd0":
        bw = nrd0(x)

    kde = KDEUnivariate(x)
    kde.fit(
        kernel=kernel,
        bw=bw,
        weights=weight,
        adjust=params["adjust"],
        cut=params["cut"],
        clip=params["clip"],
    )

    if has_bounds:
        # Boundary correction reflects the tails back into the domain.
        x2 = np.linspace(kde.support[0], kde.support[-1], params["n"])
    else:
        x2 = np.linspace(range[0], range[1], params["n"])

    y = kde.evaluate(x2)

    # Evaluations outside the kernel domain return np.nan,
    # these values and corresponding x2s are dropped.
    # The kernel domain is defined by the values in x, but
    # the evaluated values in x2 could have a much wider range.
    not_nan = ~np.isnan(y)
    x2 = x2[not_nan]
    y = y[not_nan]

    if has_bounds:
        x2, y = fit_density_to_bounds(x2, y, range, bounds)

    return frame.new(
        {
            "x": x2,
            "density": y,
            "scaled": y / np.max(y) if len(y) else [],
            "count": y * n,
            "n": n,
        },
        backend=backend,
        n=len(x2),
    )


def nrd0(x: FloatArrayLike) -> float:
    """
    Estimate the bandwidth using the `nrd0` rule

    If the estimated spread is zero, use the absolute value of the
    first observation, or 1 if that observation is zero.

    Parameters
    ----------
    x :
        Observations used to estimate the density.

    Returns
    -------
    :
        Estimated bandwidth for `x`.
    """
    from scipy.stats import iqr

    n = len(x)
    if n < 1:
        raise ValueError(
            "Need at least 2 data points to compute the nrd0 bandwidth."
        )

    std: float = np.std(x, ddof=1)
    std_estimate = iqr(x) / 1.349
    low_std = min(std, std_estimate)
    if low_std == 0:
        if std == 0 or np.ptp(x) == 0:
            low_std = np.abs(np.asarray(x)[0]) or 1
        else:
            low_std = std
    return 0.9 * low_std * (n**-0.2)


def fit_density_to_bounds(
    x: FloatArray,
    y: FloatArray,
    range: CoordRange | tuple[np.floating, np.floating],
    bounds: tuple[float, float],
) -> tuple[FloatArray, FloatArray]:
    """
    Fit calculated density to the given bounds

    Parameters
    ----------
    x :
        Points at which the density is estimated. `x` is expected to
        to include all values of the density grid.
    y :
        Estimated density.
    range :
    bounds :
        Valid boundary (domain) of the x values.

    Returns
    -------
    x_bound :
        Points that fall within the bounds at which the density is
        estimated.
    y_bound :
        Estimated densities at points within the bounds.
    """

    def interpolate(x2: FloatArray) -> FloatArray:
        # Interpolate (linearly) along the density function
        # The values at points beyond (left or right) the original
        # grid (x) are zero.
        return np.interp(x2, x, y, left=0, right=0)

    # The boundary corrections work by:
    # 1. reflecting values outside the bounds so that they fall within
    #    the bounds to give a correction values
    # 2. adding the correction values to the original density
    new_range = max(range[0], bounds[0]), min(range[1], bounds[1])
    x_bound = np.linspace(new_range[0], new_range[1], len(x))
    y_bound = (
        interpolate(x_bound)
        + interpolate(2 * bounds[0] - x_bound)
        + interpolate(2 * bounds[1] - x_bound)
    )
    return x_bound, y_bound
