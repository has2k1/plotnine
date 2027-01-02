from __future__ import annotations

from typing import TYPE_CHECKING
from warnings import warn

import narwhals as nw
import numpy as np

from .. import _frame as frame
from ..doctools import document
from ..exceptions import PlotnineWarning
from .stat import stat

if TYPE_CHECKING:
    from typing import Any

    from plotnine._frame import DataFrame
    from plotnine.iapi import pos_scales
    from plotnine.typing import FloatArray, RealArray, RealArrayLike


@document
class stat_ellipse(stat):
    """
    Calculate normal confidence interval ellipse

    {usage}

    Parameters
    ----------
    {common_parameters}
    type : Literal["t", "norm", "euclid"], default="t"
        The type of ellipse.
        `t` assumes a multivariate t-distribution.
        `norm` assumes a multivariate normal distribution.
        `euclid` draws a circle with the radius equal to
        `level`, representing the euclidean distance from the center.

    level : float, default=0.95
        The confidence level at which to draw the ellipse.
    segments : int, default=51
        Number of segments to be used in drawing the ellipse.

    See Also
    --------
    plotnine.geom_path : The default `geom` for this `stat`.
    """

    REQUIRED_AES = {"x", "y"}
    DEFAULT_PARAMS = {
        "geom": "path",
        "type": "t",
        "level": 0.95,
        "segments": 51,
    }
    DROPPED_AES = ["weight"]

    def compute_group(self, data: DataFrame, scales: pos_scales) -> DataFrame:
        import scipy.stats as stats
        from scipy import linalg

        level = self.params["level"]
        segments = self.params["segments"]
        type_ = self.params["type"]

        dfn = 2
        dfd = len(data) - 1

        def empty() -> DataFrame:
            return frame.new(
                {
                    "x": frame.series(
                        [], backend=data.implementation, dtype=nw.Float64
                    ),
                    "y": frame.series(
                        [], backend=data.implementation, dtype=nw.Float64
                    ),
                },
                backend=data.implementation,
            )

        if dfd < 3:
            warn("Too few points to calculate an ellipse", PlotnineWarning)
            return empty()

        if type_ not in ("t", "norm", "euclid"):
            raise ValueError(f"Unknown value for type={type_}")

        m: FloatArray = data.select("x", "y").to_numpy().astype(float)

        # The stats used to create the ellipse. Degenerate data, e.g.
        # a constant variable or perfectly correlated points, gives a
        # singular covariance matrix with no ellipse to draw. Warn and
        # draw nothing for this group, as with too few points, instead
        # of failing the whole plot.
        try:
            # cov_trob divides by the singular values, which are zero
            # for degenerate data; the resulting non-finite values are
            # reported by the warning below, not as RuntimeWarnings.
            with np.errstate(divide="ignore", invalid="ignore"):
                if type_ == "t":
                    res = cov_trob(m)
                    cov = res["cov"]
                    center = res["center"]
                elif type_ == "norm":
                    cov = np.cov(m, rowvar=False)
                    center = np.mean(m, axis=0)
                else:  # euclid
                    cov = np.cov(m, rowvar=False)
                    cov = np.diag(np.repeat(np.diag(cov).min(), 2))
                    center = np.mean(m, axis=0)

                # numpy's cholesky function does not guarantee
                # upper/lower triangular factorization.
                chol_decomp = linalg.cholesky(cov, lower=False)

            if not np.isfinite(chol_decomp).all():
                raise ValueError("Non-finite covariance matrix")
        except (ValueError, np.linalg.LinAlgError):
            warn(
                "Cannot calculate an ellipse for degenerate data "
                "with a singular covariance matrix",
                PlotnineWarning,
            )
            return empty()

        # Parameters of the ellipse
        if type_ == "euclid":
            radius = level / chol_decomp.max()
        else:
            radius = np.sqrt(dfn * stats.f.ppf(level, dfn, dfd))

        space = np.linspace(0, 2 * np.pi, segments)

        # Catesian coordinates
        unit_circle = np.column_stack([np.cos(space), np.sin(space)])
        res = center + radius * np.dot(unit_circle, chol_decomp)

        return frame.new(
            {"x": res[:, 0], "y": res[:, 1]}, backend=data.implementation
        )


def cov_trob(
    x: RealArray,
    wt: RealArrayLike | None = None,
    cor: bool = False,
    center: RealArrayLike | bool = True,
    nu: float = 5,
    maxit: int = 25,
    tol: float = 0.01,
) -> dict[str, Any]:
    """
    Estimate covariance under a multivariate t distribution

    This port of `MASS::cov.trob` offers some resistance to outliers
    but has a low breakdown point.

    Parameters
    ----------
    x :
        Data matrix with one observation per row. All values must be finite.
    wt :
        Frequency of each observation. Weights must be non-negative
        and at least one must be positive. The default is equal weights.
    cor :
        If `True`, also return the correlation matrix.
    center :
        Use `True` to estimate the centre by maximum likelihood or
        `False` to use the origin. To fix the centre elsewhere, supply
        one value per column of `x`.
    nu :
        Degrees of freedom of the t distribution. This must exceed 2
        for the covariance matrix to be finite.
    maxit :
        Maximum number of iterations.
    tol :
        Stop when every weight changes by less than this amount.

    Returns
    -------
    :
        The fitted covariance matrix (`cov`), centre (`center`),
        number of observations with positive weight (`n_obs`) and
        zero-based index of the last iteration (`iter`). The result
        also includes `cor` when requested and `wt0` when weights
        are supplied.

    References
    ----------
    - J. T. Kent, D. E. Tyler and Y. Vardi (1994) A curious likelihood
      identity for the multivariate t-distribution. *Communications in
      Statistics-Simulation and Computation* **23**, 441-453.

    - Venables, W. N. and Ripley, B. D. (1999) *Modern Applied
      Statistics with S-PLUS*. Third Edition. Springer.

    """
    from scipy import linalg

    def test_values(x: RealArray) -> None:
        if np.isnan(x).any() or np.isinf(x).any():
            raise ValueError("Missing or infinite values in 'x'")

    def scale_simp(
        x: RealArray, center: RealArray, n: int, p: int
    ) -> RealArray:
        return x - np.repeat([center], n, axis=0)

    x = np.asarray(x)
    n, p = x.shape
    test_values(x)
    ans: dict[str, Any] = {}

    if wt is None:
        weights = np.ones(n)
    else:
        weights = np.asarray(wt)
        ans["wt0"] = weights

        if len(weights) != n:
            raise ValueError(
                "length of 'wt' must equal number of observations."
            )
        if any(weights < 0):
            raise ValueError("Negative weights not allowed.")
        if not np.sum(weights):
            raise ValueError("No positive weights.")

        positive = weights > 0
        x = x[positive, :]
        weights = weights[positive]
        n, _ = x.shape

    weights = weights[:, np.newaxis]

    # loc
    use_loc = False
    if isinstance(center, bool):
        if center:
            loc = np.sum(weights * x, axis=0) / weights.sum()
            use_loc = True
        else:
            loc = np.zeros(p)
    else:
        if len(center) != p:
            raise ValueError("'center' is not the right length")
        loc = np.asarray(center)

    # Default values for the typechecker
    iteration = 0
    X = np.array([], ndmin=x.ndim)

    w = weights * (1 + p / nu)
    for iteration in range(maxit):
        w0 = w
        X = scale_simp(x, loc, n, p)
        _, s, v = linalg.svd(np.sqrt(w / np.sum(w)) * X)
        wX = X @ v.T @ np.diag(np.full(p, 1 / s))
        Q = np.squeeze((wX**2) @ np.ones(p))
        w = (weights * (nu + p)) / (nu + Q)[:, np.newaxis]
        if use_loc:
            loc = np.sum(w * x, axis=0) / w.sum()
        if all(np.abs(w - w0) < tol):
            break
    else:  # nobreak
        _c1 = np.mean(w) - np.mean(weights) > tol
        _c2 = np.abs(np.mean(w * Q) / p - 1) > tol  # pyright: ignore
        if _c1 and _c2:
            warn("Convergence probably failed.", PlotnineWarning)

    _a = np.sqrt(w) * X
    cov = (_a.T @ _a) / np.sum(weights)

    if cor:
        sd = np.sqrt(np.diag(cov))
        ans["cor"] = (cov / sd) / np.repeat([sd], p, axis=0).T

    ans.update(
        cov=cov,
        center=loc,
        n_obs=n,
        iter=iteration,
    )
    return ans
