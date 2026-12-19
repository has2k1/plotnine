from typing import TYPE_CHECKING, cast

import numpy as np

from .._utils import frame
from ..doctools import document
from ..mapping.evaluation import after_stat
from .density import get_var_type, kde
from .stat import stat

if TYPE_CHECKING:
    from plotnine.typing import FloatArray


@document
class stat_pointdensity(stat):
    """
    Compute density estimation for each point

    {usage}

    Parameters
    ----------
    {common_parameters}
    package : Literal["statsmodels", "scipy", "sklearn"], default="statsmodels"
        Density estimator to use. With the default `"statsmodels"`,
        plotnine evaluates a Gaussian kernel directly for continuous
        variables, using one bandwidth per variable. Categorical variables,
        cross-validated bandwidths and other specialised options require
        statsmodels.
    kde_params : dict, default=None
        Keyword arguments for the density estimator. For the default
        estimator, `bw` can be `"normal_reference"` or a bandwidth
        for each variable.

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
    "density"   # Computed density at a point
    ```

    """
    REQUIRED_AES = {"x", "y"}
    DEFAULT_AES = {"color": after_stat("density")}
    DEFAULT_PARAMS = {
        "geom": "density_2d",
        "package": "statsmodels",
        "kde_params": None,
    }
    CREATES = {"density"}

    def setup_params(self, data):
        params = self.params
        if params["kde_params"] is None:
            params["kde_params"] = {}

        kde_params = params["kde_params"]
        if params["package"] == "statsmodels":
            params["package"] = "statsmodels-m"
            if "var_type" not in kde_params:
                x_type = get_var_type(data["x"])
                y_type = get_var_type(data["y"])
                kde_params["var_type"] = f"{x_type}{y_type}"

    def compute_group(self, data, scales):
        package = self.params["package"]
        kde_params = self.params["kde_params"]

        x = cast("FloatArray", frame.to_numpy(data["x"]))
        y = cast("FloatArray", frame.to_numpy(data["y"]))
        var_data = np.array([x, y]).T
        density = kde(var_data, var_data, package, **kde_params)

        return frame.frame_like(
            data,
            {
                "x": data["x"],
                "y": data["y"],
                "density": density.flatten(),
            },
        )
