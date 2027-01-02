from __future__ import annotations

import typing

import numpy as np

from .. import _frame as frame
from ..exceptions import PlotnineError
from ..scales.scale_discrete import scale_discrete

if typing.TYPE_CHECKING:
    from typing import Literal

    import numpy.typing as npt
    from narwhals import Implementation

    from plotnine._frame import DataFrame, Series
    from plotnine.scales.scale import scale
    from plotnine.typing import FloatArray, FloatArrayLike


__all__ = (
    "freedman_diaconis_bins",
    "breaks_from_bins",
    "breaks_from_binwidth",
    "assign_bins",
    "cut",
    "fuzzybreaks",
)


def freedman_diaconis_bins(a: npt.ArrayLike) -> int:
    """
    Calculate number of hist bins using Freedman-Diaconis rule.
    """
    from scipy.stats import iqr

    # From http://stats.stackexchange.com/questions/798/
    a = np.asarray(a)
    h = 2 * iqr(a, nan_policy="omit") / (len(a) ** (1 / 3))

    # fall back to sqrt(a) bins if iqr is 0
    if h == 0:
        bins = np.ceil(np.sqrt(a.size))
    else:
        bins = np.ceil((np.nanmax(a) - np.nanmin(a)) / h)

    return int(bins)


def breaks_from_binwidth(
    x_range: tuple[float, float],
    binwidth: float,
    center: float | None = None,
    boundary: float | None = None,
) -> FloatArray:
    """
    Calculate breaks given binwidth

    Parameters
    ----------
    x_range :
        Range over with to calculate the breaks. Must be
        of size 2.
    binwidth :
        Separation between the breaks
    center :
        The center of one of the bins
    boundary :
        A boundary between two bins

    Returns
    -------
    out : array_like
        Sequence of break points.
    """
    if binwidth <= 0:
        raise PlotnineError("The 'binwidth' must be positive.")

    if boundary is not None and center is not None:
        raise PlotnineError(
            "Only one of 'boundary' and 'center' may be specified."
        )
    elif boundary is None:
        # When center is None, put the min and max of data in outer
        # half of their bins
        boundary = binwidth / 2
        if center is not None:
            boundary = center - boundary

    shift = np.floor((x_range[0] - boundary) / binwidth)
    origin = boundary + shift * binwidth
    # The nextafter reduction prevents numerical roundoff in the
    # binwidth from creating an extra break beyond the one that
    # includes x_range[1].
    max_x = np.nextafter(x_range[1] + binwidth, -np.inf)
    breaks = np.arange(origin, max_x, binwidth)
    return breaks


def breaks_from_bins(
    x_range: tuple[float, float],
    bins: int = 30,
    center: float | None = None,
    boundary: float | None = None,
) -> FloatArray:
    """
    Calculate breaks given binwidth

    Parameters
    ----------
    x_range :
        Range over with to calculate the breaks. Must be
        of size 2.
    bins :
        Number of bins
    center :
        The center of one of the bins
    boundary :
        A boundary between two bins

    Returns
    -------
    out : array_like
        Sequence of break points.
    """
    if bins < 1:
        raise PlotnineError("Need at least one bin.")
    elif bins == 1:
        binwidth = x_range[1] - x_range[0]
        boundary = x_range[1]
    else:
        binwidth = (x_range[1] - x_range[0]) / (bins - 1)

    return breaks_from_binwidth(x_range, binwidth, center, boundary)


def assign_bins(
    x: FloatArrayLike | Series,
    breaks: FloatArrayLike,
    weight: FloatArrayLike | Series | None = None,
    pad: bool = False,
    closed: Literal["right", "left"] = "right",
    *,
    backend: Implementation | None = None,
) -> DataFrame:
    """
    Assign values to bins defined by the break points

    Parameters
    ----------
    x :
        Values to be binned.
    breaks :
        Sequence of break points.
    weight :
        Weight of each value in `x`. Used in creating the frequency
        table. If `None`, then each value in `x` has a weight of 1.
    pad :
        If `True`, add empty bins at either end of `x`.
    closed :
        Whether the right or left edges of the bins are part of the
        bin. Values on the outer edges are always included.
    backend :
        Library for the result. If `None`, use the library of `x` if it
        is a series, otherwise use the default library.

    Returns
    -------
    :
        Counts and densities for each bin.
    """
    if backend is None:
        backend = frame.backend_of(x)

    x = frame.to_numpy(x)
    breaks = np.asarray(breaks)
    right = closed == "right"
    # If weight not supplied to, use one (no weight)
    if weight is None:
        weight = np.ones(len(x))
    else:
        weight = np.array(frame.to_numpy(weight), dtype=float)
        weight[np.isnan(weight)] = 0

    bin_idx = cut(x, breaks, right=right, include_lowest=True)
    if not right:
        # The last bin includes both edges, just like the first bin
        # does when the bins are closed on the right.
        bin_idx[x == breaks[-1]] = len(breaks) - 2
    bin_widths = np.diff(breaks)
    bin_x = (breaks[:-1] + breaks[1:]) * 0.5

    # A weighted frequency table, where the empty bins
    # have a count of zero
    valid = ~np.isnan(bin_idx)
    bin_count = np.bincount(
        bin_idx[valid].astype(int),
        weights=weight[valid],
        minlength=len(bin_x),
    )

    if pad:
        bw0 = bin_widths[0]
        bwn = bin_widths[-1]
        bin_count = np.hstack([0, bin_count, 0])
        bin_widths = np.hstack([bw0, bin_widths, bwn])
        bin_x = np.hstack([bin_x[0] - bw0, bin_x, bin_x[-1] + bwn])

    return result_dataframe(bin_count, bin_x, bin_widths, backend=backend)


def result_dataframe(
    count: FloatArray,
    x: FloatArray,
    width: FloatArray,
    xmin: FloatArray | None = None,
    xmax: FloatArray | None = None,
    *,
    backend: Implementation,
) -> DataFrame:
    """
    Create a dataframe to hold bin information
    """
    if xmin is None:
        xmin = x - width / 2

    if xmax is None:
        xmax = x + width / 2

    # Eliminate any numerical roundoff discrepancies
    # between the edges
    xmin[1:] = xmax[:-1]
    total = np.sum(np.abs(count))
    density = (count / width) / (total or 1)

    return frame.new(
        {
            "count": count,
            "x": x,
            "xmin": xmin,
            "xmax": xmax,
            "width": width,
            "density": density,
            "ncount": count / (np.max(np.abs(count)) or 1),
            "ndensity": density / (np.max(np.abs(density)) or 1),
            "ngroup": total,
        },
        backend=backend,
    )


def fuzzybreaks(
    scale: scale,
    breaks: FloatArrayLike | None = None,
    boundary: float | None = None,
    binwidth: float | None = None,
    bins: int = 30,
    right: bool = True,
) -> FloatArray:
    """
    Compute fuzzy breaks

    For a continuous scale, fuzzybreaks "preserve" the range of
    the scale. The fuzzing is close to numerical roundoff and
    is visually imperceptible.

    Parameters
    ----------
    scale : scale
        Scale
    breaks : array_like
        Sequence of break points. If provided and the scale is not
        discrete, they are returned.
    boundary : float
        First break. If `None` a suitable on is computed using
        the range of the scale and the binwidth.
    binwidth : float
        Separation between the breaks
    bins : int
        Number of bins
    right : bool
        If `True` the right edges of the bins are part of the
        bin. If `False` then the left edges of the bins are part
        of the bin.

    Returns
    -------
    out : array_like
    """
    from mizani.utils import round_any

    # Each category occupies one unit even when its tick is hidden.
    if isinstance(scale, scale_discrete):
        return 0.5 + np.arange(len(scale.final_limits) + 1)

    if breaks is not None:
        return np.asarray(scale.transform(breaks))

    recompute_bins = binwidth is not None
    srange: tuple[float, float] = scale.final_limits

    if binwidth is None or np.isnan(binwidth):
        if srange[0] == srange[1]:
            return _adjust_breaks(srange[0] + np.array([-0.5, 0.5]), right)
        binwidth = (srange[1] - srange[0]) / bins

    if boundary is None or np.isnan(boundary):
        boundary = round_any(srange[0], binwidth, np.floor)

    if recompute_bins:
        bins = int(np.ceil((srange[1] - boundary) / binwidth))

    # To minimise precision errors, we do not pass the boundary and
    # binwidth into np.arange as params. The resulting breaks
    # can then be adjusted to the next floating point number.
    breaks = np.arange(
        boundary, srange[1] + binwidth, binwidth, dtype=np.float64
    )
    return _adjust_breaks(breaks, right)


def _adjust_breaks(breaks: FloatArray, right: bool) -> FloatArray:
    """
    Adjust breaks to include/exclude every right break

    If right=True, the breaks create intervals closed on right
    i.e. [_] (_] (_] (_]
    If right=False, the breaks create intervals closed on the left
    i.e. [_) [_) [_) [_]
    """
    limit, idx = (np.inf, 0) if right else (-np.inf, -1)
    fuzzy = np.nextafter(breaks, limit)
    fuzzy[idx] = np.nextafter(breaks[idx], -limit)
    return fuzzy


def cut(
    x: FloatArrayLike,
    bins: FloatArrayLike,
    right: bool = True,
    include_lowest: bool = False,
) -> FloatArray:
    """
    Return the indices of the bins to which the values belong

    This is equivalent to `pandas.cut(x, bins, labels=False)`.

    Parameters
    ----------
    x :
        Values to be binned.
    bins :
        Monotonically increasing edges of the bins.
    right :
        Whether the bins include their right edges. If False, they
        include their left edges.
    include_lowest :
        Whether the first bin should include its left edge.

    Returns
    -------
    out :
        The 0-based index of the bin of each value. The values
        outside the bins and the missing values get NaN.
    """
    x = np.asarray(x)
    bins = np.asarray(bins)
    if not np.all(bins[1:] > bins[:-1]):
        raise PlotnineError("Bin edges must be strictly increasing.")
    if x.dtype.kind not in "iu":
        x = x.astype(float, copy=False)
    elif bins.dtype.kind in "iu" and np.result_type(x, bins).kind == "f":
        # NumPy promotes signed integers mixed with uint64 to float.
        x = x.astype(object)
        bins = bins.astype(object)
    ids = np.searchsorted(bins, x, side="left" if right else "right")
    if include_lowest:
        ids[x == bins[0]] = 1

    missing = (ids == len(bins)) | (ids == 0)
    result = (ids - 1).astype(float)
    result[missing] = np.nan
    return result
