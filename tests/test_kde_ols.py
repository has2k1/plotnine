"""
Numerical comparisons of density estimates and smooths with statsmodels
"""

import numpy as np
import pandas as pd
import pytest

from plotnine import (
    aes,
    geom_density_2d,
    geom_pointdensity,
    geom_smooth,
    ggplot,
)
from plotnine.data import mtcars
from plotnine.stats._kde import KDEUnivariate, kde_multivariate
from plotnine.stats._ols import add_constant, fit_least_squares

sm = pytest.importorskip("statsmodels.api")

rng = np.random.default_rng(123)
x = np.hstack([rng.normal(0, 1, 200), rng.normal(4, 0.5, 80)])
points = np.linspace(x.min() - 1, x.max() + 1, 256)


def statsmodels_evaluate(kde, points):
    """
    Evaluate the density as plotnine did with statsmodels
    """
    try:
        y = kde.evaluate(points)
        if np.isscalar(y) and np.isnan(y):
            raise ValueError
    except ValueError:
        y = []
        for p in points:
            r = kde.evaluate(p)
            y.append(r if isinstance(r, (float, int)) else r[0])
    return np.asarray(y, dtype=float)


@pytest.mark.parametrize(
    "kernel", ["gau", "epa", "uni", "tri", "biw", "triw", "cos", "cos2"]
)
@pytest.mark.parametrize(
    "bw", ["normal_reference", "scott", "silverman", 0.3, lambda x, k: 0.4]
)
@pytest.mark.parametrize("weighted", [False, True])
def test_kde_univariate(kernel, bw, weighted: bool) -> None:
    weights = rng.uniform(0.5, 2, len(x)) if weighted else None

    kwargs = {
        "kernel": kernel,
        "bw": bw,
        "adjust": 1.2,
        "cut": 2,
        "clip": (-1.5, np.inf),
    }
    expected = sm.nonparametric.KDEUnivariate(x).fit(
        fft=kernel == "gau" and not weighted,
        weights=weights.copy() if weights is not None else None,
        **kwargs,
    )
    result = KDEUnivariate(x).fit(weights=weights, **kwargs)

    assert result.bw == expected.bw
    assert result.support[0] == pytest.approx(expected.support[0])
    assert result.support[1] == pytest.approx(expected.support[-1])

    y_expected = statsmodels_evaluate(expected, points)
    y_result = result.evaluate(points)
    np.testing.assert_array_equal(np.isnan(y_result), np.isnan(y_expected))
    np.testing.assert_allclose(y_result, y_expected, rtol=1e-12)


def test_kde_univariate_errors():
    with pytest.raises(ValueError, match="Unknown kernel"):
        KDEUnivariate(x).fit(kernel="xyz")

    with pytest.raises(ValueError, match="not understood"):
        KDEUnivariate(x).fit(bw="xyz")

    with pytest.raises(RuntimeError, match="bandwidth is 0"):
        KDEUnivariate(np.ones(10)).fit()


def test_kde_multivariate():
    from statsmodels.nonparametric.kernel_density import KDEMultivariate

    data = np.column_stack([rng.normal(size=300), rng.normal(size=300) * 3])
    grid = np.column_stack(
        [rng.uniform(-3, 3, 1000), rng.uniform(-9, 9, 1000)]
    )
    expected = KDEMultivariate(data, var_type="cc").pdf(grid)
    result = kde_multivariate(data, grid, var_type="cc")
    np.testing.assert_allclose(result, expected, rtol=1e-14)

    # A given bandwidth
    expected = KDEMultivariate(data, var_type="cc", bw=[0.5, 1]).pdf(grid)
    result = kde_multivariate(data, grid, bw=[0.5, 1], var_type="cc")
    np.testing.assert_allclose(result, expected, rtol=1e-14)

    with pytest.raises(ValueError):
        kde_multivariate(data, grid, var_type="cu")

    with pytest.raises(ValueError):
        kde_multivariate(data, grid, bw="cv_ml")


@pytest.mark.parametrize("geom", [geom_density_2d, geom_pointdensity])
@pytest.mark.parametrize(
    ("ordered", "override", "expected"),
    [(False, None, "uc"), (True, None, "oc"), (True, "cc", "cc")],
)
def test_categorical_kde(
    geom: type[geom_density_2d] | type[geom_pointdensity],
    ordered: bool,
    override: str | None,
    expected: str,
) -> None:
    data = pd.DataFrame(
        {
            "x": pd.Categorical(["a", "b"] * 6, ordered=ordered),
            "y": range(12),
        }
    )
    options = {"var_type": override} if override else None
    plot = ggplot(data, aes("x", "y", group=1)) + geom(kde_params=options)
    params = plot.build().layers[0].stat.params
    assert params["kde_params"]["var_type"] == expected


def test_mixed_pointdensity() -> None:
    data = pd.DataFrame({"x": x, "y": np.arange(len(x)) % 3})
    plot = ggplot(data, aes("x", "y")) + geom_pointdensity(
        kde_params={"var_type": "cu"}
    )
    expected = sm.nonparametric.KDEMultivariate(data.to_numpy(), var_type="cu")
    np.testing.assert_allclose(
        plot.layer_data()["density"], expected.pdf(), rtol=1e-14
    )


@pytest.mark.parametrize("method", ["ols", "wls", "glm"])
def test_smooth_predictions(method: str) -> None:
    rng = np.random.default_rng(456)
    xs = np.linspace(0, 10, 100)
    ys = 2 + 0.5 * xs + rng.normal(size=len(xs))
    weights = rng.uniform(0.5, 2, len(xs))
    data = pd.DataFrame({"x": xs, "y": ys, "w": weights})
    mapping = aes("x", "y", weight="w") if method == "wls" else aes("x", "y")
    level = 0.9
    plot = ggplot(data, mapping) + geom_smooth(method=method, level=level)
    layer = plot.layer_data()

    X = sm.add_constant(xs)
    if method == "wls":
        model = sm.WLS(ys, X, weights=weights)
    elif method == "glm":
        model = sm.GLM(ys, X)
    else:
        model = sm.OLS(ys, X)
    Xseq = sm.add_constant(np.asarray(layer["x"]))
    prediction = model.fit().get_prediction(Xseq)
    lower, upper = prediction.conf_int(alpha=1 - level).T
    np.testing.assert_allclose(
        layer["y"], prediction.predicted_mean, rtol=1e-12
    )
    np.testing.assert_allclose(layer["ymin"], lower, rtol=1e-12)
    np.testing.assert_allclose(layer["ymax"], upper, rtol=1e-12)
    if method != "glm":
        np.testing.assert_allclose(layer["se"], prediction.se_mean, rtol=1e-12)


def test_weighted_spline_predictions() -> None:
    from patsy import dmatrix  # pyright: ignore[reportAttributeAccessIssue]

    level = 0.9
    plot = ggplot(mtcars, aes("wt", "mpg", weight="hp")) + geom_smooth(
        method="wls", formula="y ~ bs(x, df=5)", level=level
    )
    layer = plot.layer_data()

    # Use the knots from the observations when predicting on the grid.
    X = dmatrix("bs(x, df=5)", {"x": mtcars["wt"]})
    Xseq = dmatrix(X.design_info, {"x": layer["x"]})
    model = sm.WLS(mtcars["mpg"], X, weights=mtcars["hp"])
    prediction = model.fit().get_prediction(Xseq)
    lower, upper = prediction.conf_int(alpha=1 - level).T
    np.testing.assert_allclose(
        layer["y"], prediction.predicted_mean, rtol=1e-12
    )
    np.testing.assert_allclose(layer["se"], prediction.se_mean, rtol=1e-12)
    np.testing.assert_allclose(layer["ymin"], lower, rtol=1e-12)
    np.testing.assert_allclose(layer["ymax"], upper, rtol=1e-12)


@pytest.mark.parametrize("weighted", [False, True])
def test_least_squares(weighted: bool) -> None:
    xs = rng.uniform(0, 10, 100)
    ys = 2 + 0.5 * xs + rng.normal(size=100)
    weights = rng.uniform(0.5, 2, 100) if weighted else None

    X = add_constant(xs)
    np.testing.assert_array_equal(X, sm.add_constant(xs))

    if weighted:
        X = np.column_stack([X, xs])
        expected = sm.WLS(ys, X, weights=weights).fit()
    else:
        expected = sm.OLS(ys, X).fit()
    result = fit_least_squares(ys, X, weights)

    np.testing.assert_allclose(result.params, expected.params, rtol=1e-12)
    np.testing.assert_allclose(
        result.covariance, expected.cov_params(), rtol=1e-12
    )
    assert result.df_resid == expected.df_resid


def test_two_point_fit() -> None:
    X = add_constant([1.0, 2.0])
    fit = fit_least_squares([3.0, 5.0], X)
    np.testing.assert_allclose(fit.predict(X), [3.0, 5.0], rtol=1e-12)
    assert fit.df_resid == 0
    assert np.isnan(fit.covariance).all()
