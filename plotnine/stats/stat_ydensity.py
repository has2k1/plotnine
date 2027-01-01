from __future__ import annotations

from contextlib import suppress
from typing import TYPE_CHECKING

import narwhals as nw
import numpy as np

from .. import _frame as frame
from ..doctools import document
from ..exceptions import PlotnineError
from .stat import stat
from .stat_density import compute_density, stat_density

if TYPE_CHECKING:
    from plotnine._frame import DataFrame
    from plotnine.iapi import pos_scales


@document
class stat_ydensity(stat):
    """
    Kernel density estimate along the `y` axis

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
        By default (`True`), estimate each density over the range of `y`
        in its group. Set `trim=False` to use the full panel range.
    n :
        Number of equally spaced points at which plotnine evaluates
        the kernel density directly. The default is `1024`. This does
        not require statsmodels.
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
    scale :
        With `"area"` (the default), violins have equal areas before
        trimming. Use `"count"` to scale areas in proportion to the
        number of observations or `"width"` for equal maximum widths.

    See Also
    --------
    plotnine.geom_violin : The default `geom` for this `stat`.
    """

    _aesthetics_doc = """
    {aesthetics_table}

    **Options for computed aesthetics**

    ```python
    "width"        # Maximum width of density, [0, 1] range.
    "violinwidth"  # Shape of the violin
    ```

    Calculated aesthetics are accessed using the `after_stat` function.
    e.g. `after_stat('width')`{.py}.
    """
    REQUIRED_AES = {"x", "y"}
    NON_MISSING_AES = {"weight"}
    DEFAULT_PARAMS = {
        "geom": "violin",
        "position": "dodge",
        "adjust": 1,
        "kernel": "gaussian",
        "n": 1024,
        "trim": True,
        "bw": "nrd0",
        "scale": "area",
    }
    DEFAULT_AES = {"weight": None}
    CREATES = {"width", "violinwidth"}
    DROPPED_AES = ["weight"]

    def setup_data(self, data: DataFrame) -> DataFrame:
        if "x" not in data.columns:
            data = frame.assign(data, x=0)
        return data

    def setup_params(self, data: DataFrame) -> None:
        params = self.params

        valid_scale = ("area", "count", "width")
        if params["scale"] not in valid_scale:
            msg = "Parameter scale should be one of {}"
            raise PlotnineError(msg.format(valid_scale))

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

        missing_params = stat_density.DEFAULT_PARAMS.keys() - params.keys()
        for key in missing_params:
            params[key] = stat_density.DEFAULT_PARAMS[key]

    def compute_panel(self, data: DataFrame, scales: pos_scales) -> DataFrame:
        params = self.params
        data = self._compute_groups(data, scales)

        if not len(data):
            return data

        density = nw.col("density")
        if params["scale"] == "area":
            violinwidth = density / density.max()
        elif params["scale"] == "count":
            n = nw.col("n")
            violinwidth = density / density.max() * n / n.max()
        elif params["scale"] == "width":
            violinwidth = nw.col("scaled")
        else:
            msg = "Unknown scale value '{}'"
            raise PlotnineError(msg.format(params["scale"]))

        return data.with_columns(violinwidth=violinwidth)

    def compute_group(self, data: DataFrame, scales: pos_scales) -> DataFrame:
        n = len(data)
        if n == 0:
            return frame.new(backend=data.implementation)

        weight = data["weight"] if "weight" in data.columns else None

        if self.params["trim"]:
            range_y = data["y"].min(), data["y"].max()
        else:
            range_y = scales.y.dimension()

        dens = compute_density(data["y"], weight, range_y, self.params)

        if not len(dens):
            return dens

        x = frame.to_numpy(data["x"])
        dens = dens.with_columns(y=nw.col("x"))
        dens = frame.assign(dens, x=np.mean([x.min(), x.max()]))

        # Compute width if x has multiple values
        if len(np.unique(x)) > 1:
            dens = frame.assign(dens, width=np.ptp(x) * 0.9)

        return dens
