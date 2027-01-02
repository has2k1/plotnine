import numpy as np
import numpy.testing as npt
import pytest

from plotnine import aes, geom_point, ggplot, stat_ellipse
from plotnine.exceptions import PlotnineWarning
from plotnine.stats.stat_ellipse import cov_trob

from .data import DataFrame

data = DataFrame(
    {
        "x": [1, 2, 3, 4, 5],
        "y": [1, 4, 3, 6, 7],
        "z": [3, 4, 3, 2, 6],
    }
)


def test_ellipse():
    p = (
        ggplot(data, aes("x", "y"))
        + geom_point()
        + stat_ellipse(type="t")
        + stat_ellipse(type="norm", color="red")
        + stat_ellipse(type="euclid", color="blue")
    )

    assert p == "ellipse"


@pytest.mark.parametrize("type", ["t", "norm", "euclid"])
@pytest.mark.parametrize(
    "degenerate",
    [
        # Perfectly correlated points
        {"x": [1, 2, 3, 4, 5, 6], "y": [2, 4, 6, 8, 10, 12]},
        # A constant variable
        {"x": [1, 1, 1, 1, 1], "y": [1, 2, 3, 4, 5]},
    ],
)
def test_ellipse_degenerate_data(type, degenerate):
    # A singular covariance matrix has no ellipse to draw. Warn and
    # draw nothing for the group instead of failing the whole plot.
    # The euclid type only needs the smaller variance, so perfectly
    # correlated points still get a circle.
    p = (
        ggplot(DataFrame(degenerate), aes("x", "y"))
        + geom_point()
        + stat_ellipse(type=type)
    )
    if type == "euclid" and len(set(degenerate["x"])) > 1:
        p.draw()
    else:
        with pytest.warns(PlotnineWarning, match="singular covariance"):
            p.draw()


def test_cov_trob_2d():
    x = np.array(data[["x", "y"]])
    res = cov_trob(x, cor=True)

    # Values from MASS::cov.trob
    n_obs = 5
    center = [3.110130, 4.359847]
    cov = [[1.979174, 2.812684], [2.812684, 4.584488]]
    cor = [[1.0000000, 0.9337562], [0.9337562, 1.0000000]]

    assert res["n_obs"] == n_obs
    npt.assert_allclose(res["center"], center)
    npt.assert_allclose(res["cov"], cov)
    npt.assert_allclose(res["cor"], cor)


def test_cov_trob_3d():
    x = np.array(data[["x", "y", "z"]])
    res = cov_trob(x, cor=True)

    # Values from MASS::cov.trob
    n_obs = 5
    center = [2.844500, 3.930879, 3.543190]
    cov = [
        [1.9412275, 2.713547, 0.7242778],
        [2.7135469, 4.479363, 1.2210262],
        [0.7242778, 1.221026, 1.6008466],
    ]
    cor = [
        [1.0000000, 0.9202185, 0.4108583],
        [0.9202185, 1.0000000, 0.4559760],
        [0.4108583, 0.4559760, 1.0000000],
    ]

    assert res["n_obs"] == n_obs
    npt.assert_allclose(res["center"], center, rtol=1e-6)
    npt.assert_allclose(res["cov"], cov, rtol=1e-6)
    npt.assert_allclose(res["cor"], cor, rtol=1e-6)
