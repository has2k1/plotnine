import narwhals as nw
import numpy as np
import pandas as pd
import pytest

from plotnine import (
    aes,
    after_stat,
    facet_wrap,
    geom_contour,
    geom_contour_filled,
    ggplot,
)
from plotnine.exceptions import PlotnineError, PlotnineWarning

from .data import DataFrame, faithfuld

p0 = ggplot(faithfuld, aes("waiting", "eruptions", z="density"))


def test_default_contour_lines():
    p = p0 + geom_contour()
    assert p == "contour"


def test_contour_lines_with_bin_count():
    p = p0 + geom_contour(bins=3)
    assert p == "bins"


def test_contour_lines_with_binwidth():
    p = p0 + geom_contour(binwidth=0.01)
    assert p == "binwidth"


def test_contour_lines_with_explicit_breaks():
    p = p0 + geom_contour(breaks=[0.005, 0.01, 0.02])
    assert p == "breaks"


def test_contour_level_can_map_to_colour():
    p = p0 + geom_contour(aes(color=after_stat("level")))
    assert p == "mapped_level"


def test_duplicate_coordinates_emit_warning():
    surface = nw.from_native(faithfuld)
    data = nw.concat([surface, surface[:5]]).to_native()
    p = ggplot(data, aes("waiting", "eruptions", z="density")) + geom_contour()
    with pytest.warns(PlotnineWarning):
        p.draw_test()


def test_single_point_grid():
    # One point forms no grid cell for a contour to cross.
    data = DataFrame({"x": [1.0], "y": [1.0], "z": [1.0]})
    p = ggplot(data, aes("x", "y", z="z")) + geom_contour()
    with pytest.warns(PlotnineWarning):
        p.draw_test()


def test_unsorted_breaks():
    p = p0 + geom_contour_filled(breaks=[0.02, 0.005, 0.01])
    data = nw.from_native(p.layer_data(0))
    # Sorting the breaks also orders the band categories.
    assert list(data["level"].dtype.categories) == [
        "(0.005, 0.01]",
        "(0.01, 0.02]",
    ]


def test_contour_lines_expose_computed_variables():
    data = nw.from_native((p0 + geom_contour()).layer_data(0))
    assert {"level", "nlevel", "piece"} <= set(data.columns)
    assert data["group"].n_unique() > 1
    assert data["nlevel"].max() == 1
    levels = np.sort(data["level"].unique().to_numpy())
    assert np.allclose(np.diff(levels), 0.005)


def test_default_filled_contours():
    p = p0 + geom_contour_filled()
    assert p == "contour_filled"


def test_filled_contours_with_bin_count():
    p = p0 + geom_contour_filled(bins=4)
    assert p == "contour_filled_bins"


def test_filled_contour_levels_are_ordered():
    p = p0 + geom_contour_filled()
    data = nw.from_native(p.layer_data(0))
    assert isinstance(data["level"].dtype, nw.Enum)
    assert "subgroup" in data.columns


def test_facet_panels_share_breaks():
    surface = nw.from_native(faithfuld)
    low = surface.with_columns(panel=nw.lit("low"))
    high = surface.with_columns(
        density=nw.col("density") * 3, panel=nw.lit("high")
    )
    data = nw.concat([low, high]).to_native()

    p = (
        ggplot(data, aes("waiting", "eruptions", z="density"))
        + geom_contour()
        + facet_wrap("panel")
    )
    data = nw.from_native(p.layer_data(0))
    assert data["PANEL"].n_unique() == 2
    # Shared breaks produce one evenly spaced sequence of contour values.
    # Per-panel breaks would interleave different sequences.
    levels = np.sort(data["level"].unique().to_numpy())
    steps = np.diff(levels)
    assert np.allclose(steps, steps[0])


def test_missing_surface_values_leave_holes():
    density = faithfuld["density"].to_numpy().copy()
    density[:20] = np.nan
    data = DataFrame(
        {
            "waiting": faithfuld["waiting"],
            "eruptions": faithfuld["eruptions"],
            "density": density,
        }
    )
    p = ggplot(data, aes("waiting", "eruptions", z="density")) + geom_contour()
    with pytest.warns(PlotnineWarning):
        assert p == "missing_z"


@pytest.mark.parametrize("geom", [geom_contour, geom_contour_filled])
@pytest.mark.parametrize("axis", ["x", "y"])
@pytest.mark.parametrize("missing", [np.nan, np.inf, -np.inf])
def test_missing_grid_strip(geom, axis, missing):
    # Issue #1194: dropping a whole row or column joins its neighbours.
    coords = np.linspace(-2, 2, 17)
    x, y = np.meshgrid(coords, coords)
    z = np.exp(-((x - 0.25) ** 2 + (y + 0.15) ** 2))
    z[np.abs(x if axis == "x" else y) <= 0.5] = missing
    data = DataFrame({"x": x.ravel(), "y": y.ravel(), "z": z.ravel()})
    p = ggplot(data, aes("x", "y", z="z")) + geom(bins=8, na_rm=True)
    layer = nw.from_native(p.layer_data(0))

    # No path or polygon crosses the gap, even between its vertices.
    for _, piece in layer.group_by("group"):
        assert piece[axis].max() < 0 or piece[axis].min() > 0

    # Interpolated vertices reach the adjacent grid lines on both sides.
    values = layer[axis].to_numpy()
    edges = [values[values < 0].max(), values[values > 0].min()]
    np.testing.assert_array_max_ulp(edges, [-0.75, 0.75], maxulp=1)


def test_contour_requires_z():
    p = ggplot(faithfuld, aes("waiting", "eruptions")) + geom_contour()
    with pytest.raises(PlotnineError, match="missing aesthetics: z"):
        p.layer_data(0)


def test_contour_ignores_invalid_coordinates():
    data = DataFrame(
        {
            "x": [0.0, 1.0, 0.0, 1.0, np.nan, 0.0],
            "y": [0.0, 0.0, 1.0, 1.0, 0.0, np.inf],
            "z": [0.0, 1.0, 0.0, 1.0, 100.0, 100.0],
        }
    )
    p = ggplot(data, aes("x", "y", z="z")) + geom_contour(bins=2)
    with pytest.warns(PlotnineWarning, match="Removed 2 rows"):
        layer = p.layer_data(0)
    assert 0.5 in layer["level"].to_numpy()


def test_contour_all_z_missing():
    data = DataFrame({"x": [0, 1, 0, 1], "y": [0, 0, 1, 1], "z": [np.nan] * 4})
    p = ggplot(data, aes("x", "y", z="z")) + geom_contour_filled(bins=8)
    with pytest.warns(PlotnineWarning):
        assert len(p.layer_data(0)) == 0


@pytest.mark.parametrize("geom", [geom_contour, geom_contour_filled])
@pytest.mark.parametrize("facet", [True, False])
@pytest.mark.filterwarnings("error::plotnine.exceptions.PlotnineWarning")
def test_contour_skips_empty_surface(geom, facet):
    x, y = np.indices((6, 6), dtype=float).reshape(2, -1)
    grid = nw.from_native(DataFrame({"x": x, "y": y, "z": x * y}))
    valid = grid.with_columns(m=nw.lit("a"))
    empty = grid.with_columns(m=nw.lit("b"), z=nw.lit(np.nan))

    def contours(data):
        p = ggplot(data.to_native(), aes("x", "y", z="z"))
        p += facet_wrap("m") if facet else aes(group="m")
        return (p + geom(bins=4, na_rm=True)).layer_data(0)

    expected = contours(valid)
    for surfaces in ([valid, empty], [empty, valid]):
        result = contours(nw.concat(surfaces))
        assert "z" not in result.columns
        assert result.equals(expected)


def test_rotated_grid_draws_complete_contours():
    angle = np.pi / 6
    x, y = faithfuld["waiting"], faithfuld["eruptions"]
    data = DataFrame(
        {
            "rx": np.cos(angle) * x - np.sin(angle) * y,
            "ry": np.sin(angle) * x + np.cos(angle) * y,
            "density": faithfuld["density"],
        }
    )
    p = ggplot(data, aes("rx", "ry", z="density")) + geom_contour()
    assert p == "rotated_grid"


def test_filled_contour_palette_across_backends() -> None:
    import polars as pl
    import pyarrow as pa

    from plotnine import scale_fill_ordinal

    x, y = np.indices((4, 4)).reshape(2, -1)
    grid = {"x": x, "y": y, "z": x + y}
    for data in (pd.DataFrame(grid), pl.DataFrame(grid), pa.table(grid)):
        p = ggplot(data, aes("x", "y", z="z")) + geom_contour_filled(
            breaks=[0, 2, 4, 6]
        )
        built = p.build()
        assert isinstance(built.scales.get_scales("fill"), scale_fill_ordinal)
        fills = built.layers[0].data["fill"].to_list()
        assert list(dict.fromkeys(fills)) == ["#440154", "#21918c", "#fde725"]
