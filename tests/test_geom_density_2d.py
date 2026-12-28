import numpy as np
import pandas as pd
import pytest

from plotnine import (
    aes,
    after_stat,
    geom_density_2d,
    geom_density_2d_filled,
    geom_point,
    ggplot,
    lims,
    scale_size_radius,
    stat_density_2d,
)
from plotnine.exceptions import PlotnineWarning

n = 20
adj = n // 4

data = pd.DataFrame({"x": range(n), "y": range(n)})

p0 = ggplot(data, aes("x", "y")) + lims(x=(-adj, n + adj), y=(-adj, n + adj))


def test_contours():
    p = p0 + geom_density_2d(aes(color=after_stat("level")))
    assert p == "contours"


def test_points():
    p = (
        p0
        + geom_point(
            aes(fill=after_stat("density"), size=after_stat("density")),
            stat="density_2d",
            stroke=0,
            n=16,
            contour=False,
        )
        + scale_size_radius(range=(0, 6))
    )

    assert p == "points"


def test_polygon():
    p = p0 + stat_density_2d(aes(fill=after_stat("level")), geom="polygon")
    assert p == "polygon"


def test_density_contours_with_bin_count():
    p = p0 + geom_density_2d(bins=3)
    assert p == "bins"


def test_density_contours_use_count():
    p = p0 + geom_density_2d(contour_var="count")
    assert p == "contour_var_count"


def test_levels_parameter_is_deprecated():
    p = p0 + geom_density_2d(levels=3)
    with pytest.warns(FutureWarning, match="`levels` is deprecated"):
        p.draw_test()


def test_levels_yields_to_breaks():
    # The deprecated value lies above the density range and would produce
    # no contours. The explicit breaks must therefore determine the result.
    p = p0 + geom_density_2d(levels=[0.5], breaks=[0.001, 0.002])
    with pytest.warns(FutureWarning, match="in favour of `breaks`"):
        data = p.layer_data(0)
    assert set(data["level"]) == {0.001, 0.002}


def test_levels_yields_to_bins():
    p = p0 + geom_density_2d(levels=3, bins=5)
    with pytest.warns(FutureWarning, match="in favour of `bins`"):
        data = p.layer_data(0)
    # Match an equivalent call that omits deprecated `levels`.
    expected = (p0 + geom_density_2d(bins=5)).layer_data(0)
    assert sorted(set(data["level"])) == sorted(set(expected["level"]))


def test_no_contours_keeps_the_panel():
    # An empty contour layer must retain its panel column and schema.
    p = p0 + geom_density_2d(breaks=[100.0])
    with pytest.warns(PlotnineWarning):
        data = p.layer_data(0)
    assert len(data) == 0
    assert {"x", "y", "group", "PANEL"} <= set(data.columns)


def test_no_contours_draws():
    p = p0 + geom_density_2d(breaks=[100.0])
    with pytest.warns(PlotnineWarning):
        p.draw_test()


def test_uncontoured_density_exposes_grid_variables():
    p = p0 + geom_density_2d(contour=False)
    data = p.layer_data(0)
    assert {"density", "ndensity", "count", "n"} <= set(data.columns)
    assert data["ndensity"].max() == 1


@pytest.mark.parametrize("last_y", [np.nan, 3.0])
def test_density_uses_complete_pairs(last_y: float) -> None:
    df = pd.DataFrame({"x": [0, 1, 2, 1], "y": [0, 2, 1, last_y]})
    stat = stat_density_2d(geom="point", contour=False, n=4)
    p = ggplot(df, aes("x", "y")) + stat + lims(y=(0, 2))
    with pytest.warns(PlotnineWarning, match="Removed 1"):
        grid = p.layer_data()

    expected = (ggplot(df.iloc[:3], aes("x", "y")) + stat).layer_data()
    assert set(grid["n"]) == {3}
    np.testing.assert_allclose(grid["density"], expected["density"])
    np.testing.assert_allclose(grid["count"], 3 * expected["density"])


def test_shared_bandwidth() -> None:
    def density(bw: float | list[float]) -> np.ndarray:
        p = p0 + stat_density_2d(
            geom="point", contour=False, n=4, kde_params={"bw": bw}
        )
        return np.asarray(p.layer_data()["density"])

    expected = density([0.5, 0.5])
    np.testing.assert_allclose(density(0.5), expected)
    np.testing.assert_allclose(density([0.5]), expected)
    for bw in (0, -1, np.nan, np.inf):
        with pytest.raises(ValueError, match="finite and positive"):
            density([0.5, bw])


def test_contoured_density_excludes_grid_variables():
    p = p0 + geom_density_2d()
    data = p.layer_data(0)
    assert not {"z", "density", "ndensity", "count", "n"} & set(data.columns)


def test_default_uses_more_than_three_contour_levels():
    data = (p0 + geom_density_2d()).layer_data(0)
    # The former five-band default produced only three contour levels for
    # this fixture. The new ten-band default must produce more.
    assert len(data["level"].unique()) > 3


def test_default_filled_density_contours():
    p = p0 + geom_density_2d_filled()
    assert p == "filled"
