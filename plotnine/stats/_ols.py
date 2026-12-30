"""Ordinary and weighted least squares for linear smooths"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

import numpy as np

if TYPE_CHECKING:
    from plotnine.typing import FloatArray, FloatArrayLike


__all__ = ("fit_least_squares", "add_constant")


def add_constant(x: FloatArrayLike) -> FloatArray:
    """
    Add a column of ones before the column(s) of x
    """
    x = np.asarray(x, dtype=float)
    if x.ndim == 1:
        x = x[:, None]
    return np.column_stack([np.ones(len(x)), x])


@dataclass
class LeastSquaresResults:
    """Fitted coefficients, their covariance and residual degrees of freedom"""

    params: FloatArray
    covariance: FloatArray
    df_resid: int

    def predict(self, X: FloatArrayLike) -> FloatArray:
        """Predict the mean response for each row of the design matrix"""
        return np.asarray(X) @ self.params


def fit_least_squares(
    y: FloatArrayLike,
    X: FloatArrayLike,
    weights: FloatArrayLike | None = None,
) -> LeastSquaresResults:
    """
    Fit a linear model with ordinary or weighted least squares

    Parameters
    ----------
    y :
        Response
    X :
        Design matrix
    weights :
        Weights of the observations. If given, the fit is a weighted
        least squares.
    """
    y = np.asarray(y, dtype=float)
    X = np.asarray(X, dtype=float)
    if weights is not None:
        sqrt_weights = np.sqrt(np.asarray(weights, dtype=float))
        X = sqrt_weights[:, None] * X
        y = sqrt_weights * y

    u, s, vt = np.linalg.svd(X, full_matrices=False)
    inverse = np.divide(1, s, out=np.zeros_like(s), where=s > 1e-15 * s.max())
    pinv = vt.T @ (inverse[:, None] * u.T)
    params = pinv @ y

    # The rank tolerance can differ from the pseudoinverse cutoff for
    # nearly singular designs.
    rank = np.linalg.matrix_rank(np.diag(s))
    df_resid = len(y) - int(rank)
    residuals = y - X @ params
    scale = residuals @ residuals / df_resid if df_resid else np.nan
    covariance = (pinv @ pinv.T) * scale
    return LeastSquaresResults(params, covariance, df_resid)
