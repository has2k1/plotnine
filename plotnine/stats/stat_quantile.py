from __future__ import annotations

from typing import TYPE_CHECKING, Any
from warnings import warn

import numpy as np

from .. import _frame as frame
from ..doctools import document
from ..exceptions import PlotnineError, PlotnineWarning
from . import _formula
from .stat import stat

if TYPE_CHECKING:
    from plotnine._frame import DataFrame
    from plotnine.iapi import pos_scales


# method_args are any of the keyword args (other than q) for
# statsmodels.regression.quantile_regression.QuantReg.fit
@document
class stat_quantile(stat):
    """
    Compute quantile regression lines

    {usage}

    Parameters
    ----------
    {common_parameters}
    quantiles : tuple, default=(0.25, 0.5, 0.75)
        Quantiles of y to compute
    formula : str, default="y ~ x"
        Formula relating y variables to x variables
    method_args : dict, default=None
        Extra arguments passed on to the model fitting method,
        [](`~statsmodels.regression.quantile_regression.QuantReg.fit`).

    See Also
    --------
    plotnine.geom_quantile : The default `geom` for this `stat`.
    statsmodels.regression.quantile_regression.QuantReg
    """

    _aesthetics_doc = """
    {aesthetics_table}

    **Options for computed aesthetics**

    ```python
    "quantile"  # quantile
    "group"     # group identifier
    ```

    Calculated aesthetics are accessed using the `after_stat` function.
    e.g. `after_stat('quantile')`{.py}.
    """

    REQUIRED_AES = {"x", "y"}
    DEFAULT_PARAMS = {
        "geom": "quantile",
        "quantiles": (0.25, 0.5, 0.75),
        "formula": "y ~ x",
        "method_args": {},
    }
    CREATES = {"quantile", "group"}
    DROPPED_AES = ["weight"]

    def setup_params(self, data: DataFrame) -> None:
        params = self.params
        if params["formula"] is None:
            params["formula"] = "y ~ x"
            warn("Formula not specified, using '{}'", PlotnineWarning)
        params["environment"] = self.environment

        try:
            iter(params["quantiles"])
        except TypeError:
            params["quantiles"] = (params["quantiles"],)

    def compute_group(self, data: DataFrame, scales: pos_scales) -> DataFrame:
        res = [
            quant_pred(q, data, self.params) for q in self.params["quantiles"]
        ]
        return frame.concat(res)


def quant_pred(q: float, data: DataFrame, params: dict[str, Any]) -> DataFrame:
    """Predict the quantile at both ends of the group's x range"""
    try:
        import statsmodels.formula.api as smf
    except ImportError as err:
        msg = (
            "stat_quantile requires statsmodels (which requires pandas). "
            "Install 'plotnine[statsmodels]'."
        )
        raise PlotnineError(msg) from err

    values = _formula.data(data)
    mod = smf.quantreg(
        params["formula"],
        values,
        eval_env=_formula.environment(params["environment"]),
    )
    reg_res = mod.fit(q=q, **params["method_args"])
    x = np.array([values["x"].min(), values["x"].max()])
    return frame.new(
        {
            "x": x,
            "quantile": q,
            "group": f"{data['group'].item(0)}-{q}",
            "y": np.asarray(reg_res.predict(_formula.predictors(x))),
        },
        backend=data.implementation,
    )
