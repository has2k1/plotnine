from __future__ import annotations

from typing import TYPE_CHECKING, cast

import numpy as np

from .. import _frame as frame
from ..doctools import document
from ..exceptions import PlotnineError
from ..mapping.evaluation import after_stat
from .stat import stat

if TYPE_CHECKING:
    from typing import Any

    from plotnine._frame import DataFrame
    from plotnine.iapi import pos_scales
    from plotnine.typing import FloatArray, FloatArrayLike


# Note: distribution should be a name from scipy.stat.distribution
@document
class stat_qq(stat):
    """
    Calculation for quantile-quantile plot

    {usage}

    Parameters
    ----------
    {common_parameters}
    distribution : str, default="norm"
        Distribution or distribution function name. The default is
        *norm* for a normal probability plot. Objects that look enough
        like a stats.distributions instance (i.e. they have a ppf
        method) are also accepted. See [scipy stats](`scipy.stats`)
        for available distributions.
    dparams : dict, default=None
        Distribution-specific shape parameters (shape parameters plus
        location and scale).
    quantiles : array_like, default=None
        Probability points at which to calculate the theoretical
        quantile values. If provided, must be the same number as
        as the sample data points. The default is to use calculated
        theoretical points, use to `alpha_beta` control how
        these points are generated.
    alpha_beta : tuple, default=(3/8, 3/8)
        Parameter values to use when calculating the quantiles.

    See Also
    --------
    plotnine.geom_qq : The default `geom` for this `stat`.
    scipy.stats.mstats.plotting_positions : Uses `alpha_beta`
        to calculate the quantiles.
    """

    _aesthetics_doc = """
    {aesthetics_table}

    **Options for computed aesthetics**

    ```python
    'theoretical'  # theoretical quantiles
    'sample'       # sample quantiles
    ```

    """
    REQUIRED_AES = {"sample"}
    DEFAULT_AES = {"x": after_stat("theoretical"), "y": after_stat("sample")}
    DEFAULT_PARAMS = {
        "geom": "qq",
        "distribution": "norm",
        "dparams": {},
        "quantiles": None,
        "alpha_beta": (3 / 8, 3 / 8),
    }

    def compute_group(self, data: DataFrame, scales: pos_scales) -> DataFrame:
        sample = cast("FloatArray", np.sort(frame.to_numpy(data["sample"])))
        theoretical = theoretical_qq(
            sample,
            self.params["distribution"],
            alpha=self.params["alpha_beta"][0],
            beta=self.params["alpha_beta"][1],
            quantiles=self.params["quantiles"],
            distribution_params=self.params["dparams"],
        )
        return frame.new(
            {"sample": sample, "theoretical": theoretical},
            backend=data.implementation,
        )


def theoretical_qq(
    x: FloatArray,
    distribution: str,
    alpha: float,
    beta: float,
    quantiles: FloatArrayLike | None,
    distribution_params: dict[str, Any],
) -> FloatArray:
    """
    Calculate theoretical qq distribution
    """
    from scipy.stats.mstats import plotting_positions

    from .distributions import get_continuous_distribution

    if quantiles is None:
        quantiles = plotting_positions(x, alpha, beta)
    elif len(quantiles) != len(x):
        raise PlotnineError(
            "The number of quantile values is not the same as "
            "the number of sample values."
        )

    cdist = get_continuous_distribution(distribution)
    return cast(
        "FloatArray",
        cdist.ppf(np.asarray(quantiles), **distribution_params),
    )
