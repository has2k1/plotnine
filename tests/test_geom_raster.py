import numpy as np
import pytest

from plotnine import aes, geom_raster, ggplot
from plotnine.exceptions import PlotnineWarning

from .data import DataFrame


def _random_grid(
    n: int, m: int | None = None, seed: int = 123, *, gap: bool = False
) -> DataFrame:
    if m is None:
        m = n
    prg = np.random.RandomState(seed)
    g = prg.uniform(size=n * m)
    x, y = np.meshgrid(range(n), range(m))
    if gap:
        y.flat[4] = 3
    return DataFrame({"x": x.ravel(), "y": y.ravel(), "g": g})


def test_square():
    data = _random_grid(5)
    p = ggplot(data, aes("x", "y", fill="g")) + geom_raster(
        interpolation="bilinear"
    )
    assert p == "square"


def test_rectangle():
    data = _random_grid(3, 5)
    p = ggplot(data, aes("x", "y", fill="g")) + geom_raster(
        interpolation="bilinear"
    )
    assert p == "rectangle"


def test_gap_no_interpolation():
    data = _random_grid(3, 2, gap=True)
    p = ggplot(data, aes("x", "y", fill="g")) + geom_raster()
    # Warns about uneven vertical intervals
    with pytest.warns(PlotnineWarning):
        assert p == "gap_no_interpolation"


def test_gap_with_interpolation():
    data = _random_grid(3, 2, gap=True)
    p = ggplot(data, aes("x", "y", fill="g")) + geom_raster(
        interpolation="bilinear"
    )
    # Warns about uneven vertical intervals
    with pytest.warns(PlotnineWarning):
        assert p == "gap_with_interpolation"


def test_discrete_fill_legend():
    # Raster cells have no border, but the legend key used to require
    # the border aesthetics
    data = pd.DataFrame(
        {"x": [1, 2, 1, 2], "y": [1, 1, 2, 2], "g": list("abba")}
    )
    p = ggplot(data, aes("x", "y", fill="g")) + geom_raster()
    p.draw_test()
