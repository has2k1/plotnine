from contextlib import suppress

import narwhals as nw
import numpy as np

from .._utils import frame
from ..doctools import document
from ..exceptions import PlotnineError
from .stat import stat
from .stat_density import compute_density, stat_density


@document
class stat_ydensity(stat):
    """
    Density estimate

    {usage}

    Parameters
    ----------
    {common_parameters}
    kernel : str, default="gaussian"
        Kernel used for density estimation. One of:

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
    adjust : float, default=1
        An adjustment factor for the `bw`. Bandwidth becomes
        `bw * adjust`{.py}.
        Adjustment of the bandwidth.
    trim : bool, default=False
        This parameter only matters if you are displaying multiple
        densities in one plot. If `False`{.py}, the default, each
        density is computed on the full range of the data. If
        `True`{.py}, each density is computed over the range of that
        group; this typically means the estimated x values will not
        line-up, and hence you won't be able to stack density values.
    n : int, default=1024
        Number of equally spaced points at which plotnine evaluates
        the kernel density directly. This does not require statsmodels.
    bw : str | float, default="nrd0"
        The bandwidth to use, If a float is given, it is the bandwidth.
        The `str` choices are:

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
    scale : Literal["area", "count", "width"], default="area"
        How to scale the violins. The options are:
        If `area` all violins have the same area, before trimming the tails.
        If `count` the areas are scaled proportionally to the number of
        observations.
        If `width` all violins have the same maximum width.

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

    def setup_data(self, data):
        if "x" not in data.columns:
            data = frame.assign(data, x=0)
        return data

    def setup_params(self, data):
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

    def compute_panel(self, data, scales):
        params = self.params
        data = super().compute_panel(data, scales)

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

    def compute_group(self, data, scales):
        n = len(data)
        if n == 0:
            return frame.empty_like(data)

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
