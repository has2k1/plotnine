"""
Inputs for statsmodels formulas in smoothers and quantile regression

The fitting and prediction dataframes use pandas regardless of the
layer's backend. Formulas can refer to functions and variables in
the scope where the plot was created.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from .._utils import frame

if TYPE_CHECKING:
    import pandas as pd
    from patsy.eval import EvalEnvironment

    from plotnine._utils.frame import DataFrame
    from plotnine.mapping._env import Environment
    from plotnine.typing import FloatArrayLike


def data(data: DataFrame) -> pd.DataFrame:
    """
    Prepare the observations for fitting a model by formula

    Converting each column separately lets Polars users omit PyArrow.

    Parameters
    ----------
    data :
        Layer data for the group being fitted.

    Returns
    -------
    :
        All columns with their original names and row order, indexed
        from zero.
    """
    import pandas as pd

    return pd.DataFrame({c: frame.to_numpy(data[c]) for c in data.columns})


def environment(
    environment: Environment,
) -> dict[str, Any] | EvalEnvironment:
    """
    Make the plot's variables and functions available to the formula

    Parameters
    ----------
    environment :
        Namespaces captured when the plot was created.

    Returns
    -------
    :
        The `eval_env` argument for the installed version of statsmodels.
        Local names take precedence over global names.
    """
    import statsmodels

    if statsmodels.__version_info__[:2] >= (0, 15):
        return dict(environment.namespace)
    return environment.to_patsy_env()


def predictors(xseq: FloatArrayLike) -> pd.DataFrame:
    """
    Prepare x values for prediction with a fitted formula

    Parameters
    ----------
    xseq :
        Values at which to predict the response, before applying any
        transformations in the formula.

    Returns
    -------
    :
        A single column named `x` with one row per value in the order
        supplied.
    """
    import pandas as pd

    return pd.DataFrame({"x": xseq})
