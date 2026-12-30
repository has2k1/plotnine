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
from plotnine.exceptions import PlotnineWarning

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
