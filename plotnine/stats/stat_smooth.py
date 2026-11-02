from __future__ import annotations

import warnings
from typing import TYPE_CHECKING

import narwhals as nw
import numpy as np

from .. import _frame as frame
from .._dependencies import is_installed
from ..doctools import document
from ..exceptions import PlotnineWarning
from .smoothers import predictdf
from .stat import stat

if TYPE_CHECKING:
    from plotnine._frame import DataFrame
    from plotnine.iapi import pos_scales


@document
class stat_smooth(stat):
    """
    A smoothed conditional mean

    {usage}

    Parameters
    ----------
    {common_parameters}
    method :
        Choose a smoothing method or supply a function. The default
        is `"auto"`.

        ```python
        "auto"       # Choose one method for the whole layer
        "lm", "ols"  # Linear Model
        "wls"        # Weighted Linear Model
        "rlm"        # Robust Linear Model
        "glm"        # Generalized linear Model
        "gls"        # Generalized Least Squares
        "lowess"     # Locally Weighted Regression (simple)
        "loess"      # Locally Weighted Regression
        "mavg"       # Moving Average
        "gpr"        # Gaussian Process Regressor
        ```

        With `method="auto"`, plotnine uses a Gaussian GLM if the
        largest group in any panel has at least 2,000 finite pairs of
        `x` and `y` values.
        For smaller groups it uses LOESS if scikit-misc is installed,
        then LOWESS if statsmodels and pandas are installed. If neither
        smoother is available, it uses a Gaussian GLM. LOWESS does not
        provide a confidence band. Changing `se` does not change the
        method.

        A custom smoother receives the plot data in its native dataframe
        library, the values of `x` at which to predict and the stat
        parameters. Return a new dataframe with `x` and the predicted
        `y`. To draw a confidence band, include `ymin` and `ymax`.
        This example uses pandas data and statsmodels.

        ```python
        def my_smoother(data, xseq, params):
            import pandas as pd
            import statsmodels.formula.api as smf

            model = smf.ols("y ~ x", data=data).fit()
            result = pd.DataFrame({"x": xseq})
            prediction = model.get_prediction(result)
            result["y"] = prediction.predicted_mean

            if params["se"]:
                alpha = 1 - params["level"]
                result["se"] = prediction.se_mean
                result["ymin"], result["ymax"] = prediction.conf_int(
                    alpha=alpha
                ).T

            return result
        ```

        Install `scikit-misc` or `plotnine[all]` to use LOESS.
    formula :
        A [Patsy formula](https://patsy.readthedocs.io/en/stable/formulas.html)
        can refer to the `x` and `y` aesthetics. Use a formula with `"lm"`,
        `"ols"`, `"wls"`, `"glm"`, `"rlm"` or `"gls"`. The default is `None`.
    se :
        Draw a confidence band when the method supports it. The default
        is `True`.
    n :
        Number of points at which to evaluate the smoother. The default
        is `80`. Some methods, including `"mavg"`, ignore this setting.
    fullrange :
        Set to `True` to extend the fit across the full range of the plot.
        The default is `False`.
    level :
        Confidence level for the band when `se=True`. The default is `0.95`.
    span :
        Fraction of observations used for each local fit in LOESS and
        LOWESS. Choose a value between 0 and 1. Larger values give a
        smoother curve. The default is `0.75`.
    method_args :
        Additional arguments for the modelling method. The default is `{}`.

    See Also
    --------
    plotnine.geom_smooth : The default `geom` for this `stat`.
    statsmodels.regression.linear_model.OLS
    statsmodels.regression.linear_model.WLS
    statsmodels.robust.robust_linear_model.RLM
    statsmodels.genmod.generalized_linear_model.GLM
    statsmodels.regression.linear_model.GLS
    statsmodels.nonparametric.smoothers_lowess.lowess
    skmisc.loess.loess
    pandas.DataFrame.rolling
    sklearn.gaussian_process.GaussianProcessRegressor

    Notes
    -----
    [](`~plotnine.geoms.geom_smooth`) and [](`~plotnine.stats.stat_smooth`) are
    effectively aliases, they both use the same arguments.
    Use [](`~plotnine.geoms.geom_smooth`) unless
    you want to display the results with a non-standard geom.
    """

    _aesthetics_doc = """
    {aesthetics_table}

    **Options for computed aesthetics**

    ```python
    "se"    # Standard error of points in bin
    "ymin"  # Lower confidence limit
    "ymax"  # Upper confidence limit
    ```

    Calculated aesthetics are accessed using the `after_stat` function.
    e.g. `after_stat('se')`{.py}.
    """

    REQUIRED_AES = {"x", "y"}
    DEFAULT_PARAMS = {
        "geom": "smooth",
        "method": "auto",
        "se": True,
        "n": 80,
        "formula": None,
        "fullrange": False,
        "level": 0.95,
        "span": 0.75,
        "method_args": {},
    }
    CREATES = {"se", "ymin", "ymax"}
    DROPPED_AES = ["weight"]

    def setup_params(self, data: DataFrame) -> None:
        params = self.params
        if (
            params["method"] == "mavg"
            and "window" not in params["method_args"]
        ):
            window = len(data) // 10
            warnings.warn(
                "No 'window' specified in the method_args. "
                f"Using window = {window}. "
                "The same window is used for all groups or "
                "facets",
                PlotnineWarning,
                stacklevel=2,
            )
            params["method_args"]["window"] = window

    def setup_data(self, data: DataFrame) -> DataFrame:
        """
        Keep finite coordinate pairs and choose a smoother for the layer

        Parameters
        ----------
        data :
            Observations after the position scales have applied their limits.

        Returns
        -------
        :
            Observations eligible for fitting.
        """
        data = data.filter(
            frame.is_finite(data["x"]) & frame.is_finite(data["y"])
        )
        params = self.params
        if params["method"] == "auto":
            counts = data.group_by("PANEL", "group").agg(nw.len().alias("n"))
            max_group = counts["n"].max() if len(counts) else 0
            params["method"] = "glm"
            if max_group < 2000:
                try:
                    from skmisc.loess import loess  # noqa: F401
                except ImportError:
                    if is_installed("pandas") and is_installed("statsmodels"):
                        params["method"] = "lowess"
                else:
                    params["method"] = "loess"

        if params["formula"]:
            allowed = {"lm", "ols", "wls", "glm", "rlm", "gls"}
            if params["method"] not in allowed:
                raise ValueError(
                    "You can only use a formula with `method` is "
                    f"one of {allowed}"
                )
            params["environment"] = self.environment

        return data

    def compute_group(self, data: DataFrame, scales: pos_scales) -> DataFrame:
        data = frame.sort(data, "x")
        n = self.params["n"]

        x = frame.to_numpy(data["x"])
        x_unique = np.unique(x)

        if len(x_unique) < 2:
            warnings.warn(
                "Smoothing requires 2 or more points. Got "
                f"{len(x_unique)}. Not enough points for smoothing. "
                "If this message a surprise, make sure the column "
                "mapped to the x aesthetic has the right dtype.",
                PlotnineWarning,
            )
            # Not enough data to fit
            return frame.new(backend=data.implementation)

        if x.dtype.kind == "i":
            if self.params["fullrange"]:
                xseq = scales.x.dimension()
            else:
                xseq = x_unique
        else:
            if self.params["fullrange"]:
                rangee = scales.x.dimension()
            else:
                rangee = [x.min(), x.max()]
            xseq = np.linspace(rangee[0], rangee[1], n)

        return predictdf(data, xseq, self.params)
