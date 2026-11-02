from __future__ import annotations

from typing import TYPE_CHECKING, cast

import numpy as np

from .. import _frame as frame
from ..doctools import document
from ..mapping.evaluation import after_stat
from .density import kde, setup_kde_params
from .stat import stat

if TYPE_CHECKING:
    from plotnine._frame import DataFrame
    from plotnine.iapi import pos_scales
    from plotnine.mapping._eval_environment import Categories
    from plotnine.typing import FloatArray


@document
class stat_pointdensity(stat):
    """
    Density estimate at each data point

    {usage}

    Parameters
    ----------
    {common_parameters}
    package :
        Choose `"statsmodels"` (the default), `"scipy"` or `"sklearn"`.
        By default, plotnine evaluates a Gaussian kernel for continuous
        variables, using one bandwidth per variable. Categorical variables,
        cross-validated bandwidths and other specialised options require
        statsmodels.
    kde_params :
        Keyword arguments for the density estimator. The default is
        `None`. For the default estimator, `bw` can be `"normal_reference"`
        or a bandwidth for each variable.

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

    def _setup_aesthetics(
        self, data: DataFrame, categories: dict[str, Categories]
    ) -> None:
        setup_kde_params(self.params, data, categories)

    def compute_group(self, data: DataFrame, scales: pos_scales) -> DataFrame:
        package = self.params["package"]
        kde_params = self.params["kde_params"]

        x = cast("FloatArray", frame.to_numpy(data["x"]))
        y = cast("FloatArray", frame.to_numpy(data["y"]))
        var_data = np.array([x, y]).T
        density = kde(var_data, var_data, package, **kde_params)

        return frame.new(
            {
                "x": data["x"],
                "y": data["y"],
                "density": density.flatten(),
            },
            backend=data.implementation,
        )
