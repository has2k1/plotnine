"""
Plots with the data of the other dataframe libraries that narwhals
supports

The whole test suite runs with pandas and polars data. These tests
check that plots with the data of other libraries can be drawn.
"""

from collections.abc import Callable
from math import nan

import narwhals as nw
import pytest

from plotnine import (
    aes,
    facet_grid,
    facet_wrap,
    geom_bar,
    geom_boxplot,
    geom_count,
    geom_histogram,
    geom_point,
    geom_smooth,
    geom_violin,
    ggplot,
)
from plotnine.data import load_dataset
from plotnine.iapi import pos_scales

pa = pytest.importorskip("pyarrow")
pytest.importorskip("polars")

mpg = load_dataset("mpg", backend="polars").to_arrow()

PLOTS = {
    "points": ggplot(mpg, aes("displ", "hwy", color="factor(cyl)"))
    + geom_point(),
    "histogram": ggplot(mpg, aes("hwy")) + geom_histogram(bins=10),
    "boxplot": ggplot(mpg, aes("class", "hwy")) + geom_boxplot(),
    "smooth": ggplot(mpg, aes("displ", "hwy")) + geom_smooth(method="lm"),
    "bar": ggplot(mpg, aes("class", fill="drv")) + geom_bar(),
    "facets": ggplot(mpg, aes("displ", "hwy"))
    + geom_point()
    + facet_grid("drv", "cyl"),
    "violin": ggplot(mpg, aes("drv", "hwy")) + geom_violin(),
}


@pytest.mark.parametrize("name", PLOTS)
def test_pyarrow_table(name):
    p = PLOTS[name]
    data = p.layer_data()
    assert isinstance(data, pa.Table)
    p.draw_test()  # pyright: ignore[reportAttributeAccessIssue]


def test_pyarrow_callback_arithmetic() -> None:
    from pyarrow import ChunkedArray

    calls = []

    def f(x: ChunkedArray) -> ChunkedArray:
        calls.append(type(x))
        return x

    df = pa.table({"x": [1, 2, 3]})
    p = ggplot(df, aes("x", "f(x) + f(x)")) + geom_point()
    assert p.layer_data()["y"].to_pylist() == [2, 4, 6]
    assert calls == [ChunkedArray, ChunkedArray]


def test_empty_polars_dataframe():
    # The columns of an empty polars dataframe have no type
    import polars as pl

    p = ggplot(pl.DataFrame({"x": [], "y": []}), aes("x", "y")) + geom_point()
    p.draw_test()  # pyright: ignore[reportAttributeAccessIssue]


def test_polars_temporal_arrays_outside_nanosecond_range() -> None:
    import numpy as np
    import polars as pl

    from plotnine import _frame as frame

    data = pl.DataFrame({"y": [1]})
    for values in (
        np.array(["2500-01-01"], dtype="datetime64[D]"),
        np.array([200000], dtype="timedelta64[D]"),
    ):
        series = frame.series(values, backend=nw.Implementation.POLARS)
        np.testing.assert_array_equal(series.to_numpy(), values)
        p = ggplot(data, aes(x=values, y="y")) + geom_point()
        p.draw_test()  # pyright: ignore[reportAttributeAccessIssue]
        assert (
            p.built.layers[0].data["x"].to_list()
            == values.astype(float).tolist()
        )
        assert len(p.built.layout.panel_params[0].x.breaks)

    with pytest.raises(OverflowError):
        frame.series(
            np.array([2**60], dtype="m8[D]"), backend=nw.Implementation.POLARS
        )


@pytest.mark.parametrize("library", ["pandas", "polars", "pyarrow"])
def test_timedelta_column(library):
    from datetime import timedelta

    import pandas as pd

    from plotnine import geom_line

    df = pd.DataFrame(
        {
            "x": [timedelta(days=i, hours=3 * i) for i in range(10)],
            "y": range(10),
        }
    )
    if library == "polars":
        import polars as pl

        df = pl.from_pandas(df)
    elif library == "pyarrow":
        df = pa.Table.from_pandas(df)

    p = ggplot(df, aes("x", "y")) + geom_line()
    p.draw_test()  # pyright: ignore[reportAttributeAccessIssue]


@pytest.fixture(params=["pandas", "polars", "pyarrow"])
def make_frame(request: pytest.FixtureRequest) -> Callable:
    import pandas as pd
    import polars as pl

    return {
        "pandas": pd.DataFrame,
        "polars": pl.DataFrame,
        "pyarrow": pa.table,
    }[request.param]


@pytest.mark.parametrize("make_frame", ["polars", "pyarrow"], indirect=True)
def test_layer_data_callback(make_frame: Callable) -> None:
    from polars import DataFrame
    from pyarrow import Table

    calls = []

    def subset(data: DataFrame | Table) -> DataFrame | Table:
        calls.append(type(data))
        return data[1:]

    df = make_frame({"x": [1, 2, 3]})
    p = ggplot(df, aes("x", "x")) + geom_point(data=subset)
    points = p.layer_data()
    assert calls == [type(df)]
    assert type(points) is type(df)
    assert nw.from_native(points, eager_only=True)["x"].to_list() == [2, 3]


def test_scale_map_native_index(make_frame: Callable) -> None:
    from plotnine import scale_x_continuous
    from plotnine.scales.scales import Scales

    df = make_frame({"x": [1, 2], "idx": [1, 1]})
    scales = Scales([scale_x_continuous(limits=(0, 3))])
    mapped = scales.map(nw.from_native(df, eager_only=True), ["x"], df["idx"])
    assert isinstance(mapped, nw.DataFrame)
    assert isinstance(mapped.to_native(), type(df))
    assert mapped["x"].to_list() == [1, 2]


@pytest.mark.pandas_only
@pytest.mark.parametrize("make_frame", ["polars", "pyarrow"], indirect=True)
def test_mixed_nullable_boolean_facets(make_frame: Callable) -> None:
    import pandas as pd

    first = pd.DataFrame({"x": [1, 2], "g": [True, False]})
    second = make_frame({"x": [3, 4, 5], "g": [True, None, False]})
    p = (
        ggplot(first, aes("x", "x"))
        + geom_point()
        + geom_point(data=second)
        + facet_wrap("g")
    )
    built = p.build()
    assert built.layout.layout["g"].to_list() == [False, True, pd.NA]
    assert built.layers[0].data.sort("x")["PANEL"].to_list() == [2, 1]
    assert built.layers[1].data.sort("x")["PANEL"].to_list() == [2, 3, 1]


@pytest.mark.pandas_only
def test_mixed_layer_backends() -> None:
    import pandas as pd
    import polars as pl

    from plotnine.stats.stat import stat

    inputs = []

    class stat_double(stat):
        def compute_group(
            self, data: nw.DataFrame, scales: pos_scales
        ) -> pd.DataFrame:
            assert isinstance(data, nw.DataFrame)
            inputs.append(type(data.to_native()))
            return data.with_columns(nw.col("y") * 2).to_pandas()

    values = {"x": [1, 2], "y": [3, 4], "facet": ["b", "a"]}
    frames = [pd.DataFrame(values), pl.DataFrame(values), pa.table(values)]
    p = ggplot(mapping=aes("x", "y")) + facet_wrap("facet")
    for df in frames:
        p += geom_point(data=df, stat=stat_double)

    built = p.build()
    assert inputs == [type(df) for df in frames for _ in range(2)]
    expected = [(1, 6, 2), (2, 8, 1)]
    for i, df in enumerate(frames):
        data = built.layers[i].data
        assert isinstance(data, nw.DataFrame)
        assert isinstance(data.to_native(), type(df))
        assert data.sort("x").select("x", "y", "PANEL").rows() == expected
        native = p.layer_data(i)
        assert isinstance(native, type(df))
        result = nw.from_native(native, eager_only=True)
        assert result.sort("x").select("x", "y", "PANEL").rows() == expected


def test_generated_line_before_layer_data() -> None:
    import numpy as np

    from plotnine import geom_hline

    df = pa.table({"x": [0, 1], "y": [0, 1]})
    p = (
        ggplot()
        + geom_hline(yintercept=np.array(1))
        + geom_point(aes("x", "y"), data=df)
    )
    assert isinstance(p.layer_data(0), pa.Table)


def test_generated_layers(make_frame: Callable) -> None:
    from plotnine import annotate, expand_limits, geom_abline, geom_vline

    df = make_frame({"x": [0, 1, 2], "y": [0, 1, 2]})
    p = (
        ggplot(df, aes("x", "y"))
        + geom_point()
        + geom_vline(xintercept=1)
        + geom_abline()
        + annotate("point", x=[0, 1.5], y=1)
        + expand_limits(y=[-1, 2.5])
    )
    points = p.layer_data(0)
    built = p.build()
    for layer in built.layers[1:]:
        assert isinstance(layer.data.to_native(), type(points))
    assert built.layers[3].data.select("x", "y").rows() == [(0, 1), (1.5, 1)]
    assert built.layout.panel_params[0].y.limits == (-1, 2.5)


def test_factor_limits(make_frame: Callable) -> None:
    from plotnine import geom_hline, scale_x_continuous, scale_x_discrete, xlim

    df = make_frame({"k": [1, 2, 1], "y": [1, 2, 3]})
    mapping = aes("factor(k)", "y")
    p = ggplot(df, mapping)
    limits = xlim(1, 2)
    for plot in (
        p + geom_point() + limits,
        p + limits + geom_point(),
        ggplot(df) + geom_point(mapping) + limits,
        ggplot(df) + limits + geom_point(mapping),
    ):
        built = plot.build()
        assert isinstance(built.scales.get_scales("x"), scale_x_discrete)
        assert built.layers[0].data["x"].to_list() == [1, 2, 1]

    for layer in (
        geom_point(aes(x="k")),
        geom_point(x=1),
        geom_hline(yintercept=1, inherit_aes=False),
    ):
        for plot in (p + layer + limits, p + limits + layer):
            built = plot.build()
            assert isinstance(built.scales.get_scales("x"), scale_x_continuous)


def test_mixed_numeric_limits(make_frame: Callable) -> None:
    from plotnine import xlim

    df = make_frame({"x": [0, 1, 2]})
    p = ggplot(df, aes("x", "x")) + geom_point() + xlim(0, 1.5)
    assert p.build().layout.panel_params[0].x.limits == (0, 1.5)


def test_date_limits(make_frame: Callable) -> None:
    from datetime import date, datetime

    from plotnine import xlim

    df = make_frame({"x": [datetime(2025, 1, 2)], "y": [1]})
    p = (
        ggplot(df, aes("x", "y"))
        + geom_point()
        + xlim(date(2025, 1, 1), date(2025, 1, 4))
    )
    assert p.build().layout.panel_params[0].x.limits == (20089, 20092)


def test_numpy_datetime_limits(make_frame: Callable) -> None:
    from datetime import datetime

    import numpy as np

    from plotnine import scale_x_datetime, xlim

    df = make_frame({"x": [datetime(2025, 1, 2)], "y": [1]})
    p = ggplot(df, aes("x", "y")) + geom_point()
    start, end = np.datetime64("2025-01-01"), np.datetime64("2025-01-03")
    for lower, expected in [(start, 20089), (None, 20090)]:
        built = (p + xlim(lower, end)).build()
        x = built.layout.panel_params[0].x
        assert isinstance(x.scale, scale_x_datetime)
        assert x.limits == (expected, 20091)
        assert built.layers[0].data["x"].to_list() == [20090]


def test_missing_timedelta(make_frame: Callable) -> None:
    from datetime import timedelta

    import numpy as np

    df = make_frame(
        {
            "x": [timedelta(seconds=1), None, timedelta(seconds=3)],
            "y": [1, 2, 3],
        }
    )
    p = ggplot(df, aes("x", "y")) + geom_point(na_rm=True)
    fig = p.draw()
    offsets = np.asarray(fig.axes[0].collections[0].get_offsets())
    np.testing.assert_allclose(offsets, [[1 / 86400, 1], [3 / 86400, 3]])


def test_numpy_timedelta_limits(make_frame: Callable) -> None:
    from datetime import timedelta

    import numpy as np

    from plotnine import scale_x_timedelta, xlim

    df = make_frame({"x": [timedelta(days=2)], "y": [1]})
    p = ggplot(df, aes("x", "y")) + geom_point()
    for limits, expected in [
        ((np.timedelta64(1, "D"), np.timedelta64(3, "D")), (1, 3)),
        ((np.timedelta64(36, "h"), None), (1.5, 2)),
    ]:
        built = (p + xlim(*limits)).build()
        x = built.layout.panel_params[0].x
        assert isinstance(x.scale, scale_x_timedelta)
        assert x.limits == expected
        assert built.layers[0].data["x"].to_list() == [2]


def test_datetime_breaks(make_frame: Callable) -> None:
    from datetime import datetime
    from zoneinfo import ZoneInfo

    from mizani.transforms import datetime_trans

    from plotnine import scale_x_datetime

    tz = ZoneInfo("Africa/Kampala")
    dates = [datetime(2025, 1, 1, h, tzinfo=tz) for h in (0, 6, 12, 18)]
    df = make_frame({"x": [None, *dates], "y": [0, 1, 2, 3, 4]})
    p = ggplot(df, aes("x", "y")) + geom_point()
    local = scale_x_datetime(date_breaks="6 hours", date_labels="%H:%M %Z")
    built = (p + local).build()
    x = built.layout.panel_params[0].x
    assert list(x.labels) == [
        "00:00 EAT",
        "06:00 EAT",
        "12:00 EAT",
        "18:00 EAT",
    ]
    assert list(x.breaks) == [20088.875, 20089.125, 20089.375, 20089.625]
    assert built.layers[0].data["x"].to_list() == pytest.approx(
        [nan, *x.breaks], nan_ok=True
    )

    utc = scale_x_datetime(
        date_breaks="6 hours",
        date_labels="%H:%M %Z",
        trans=datetime_trans(tz="UTC"),
    )
    x = (p + utc).build().layout.panel_params[0].x
    assert list(x.labels) == ["00:00 UTC", "06:00 UTC", "12:00 UTC"]
    assert list(x.breaks) == [20089, 20089.25, 20089.5]


@pytest.mark.parametrize("geom", ["bar", "count"])
def test_missing_weights(make_frame: Callable, geom: str) -> None:
    df = make_frame(
        {
            "x": [1, 1, 2, 2, 2, 3],
            "y": [1] * 6,
            "w": [1.0, nan, 2.0, 3.0, None, nan],
        }
    )
    if geom == "bar":
        p = ggplot(df, aes("x", weight="w")) + geom_bar()
        column = "count"
    else:
        p = ggplot(df, aes("x", "y", weight="w")) + geom_count()
        column = "n"

    data = p.build().layers[0].data.sort("x")
    assert data.select("x", column).rows() == [(1, 1), (2, 5), (3, 0)]
    assert data["prop"].to_list() == pytest.approx([1 / 6, 5 / 6, 0])


@pytest.mark.parametrize(
    ("x", "y", "expected"),
    [("factor(x)", "y", "uc"), ("y", "factor(x, ordered=True)", "co")],
)
def test_kde_factor_order(
    make_frame: Callable, x: str, y: str, expected: str
) -> None:
    from plotnine import geom_pointdensity

    pytest.importorskip("statsmodels")
    df = make_frame({"x": [1, 2] * 6, "y": list(range(12))})
    plot = ggplot(df, aes(x, y, group=1)) + geom_pointdensity()
    params = plot.build().layers[0].stat.params
    assert params["kde_params"]["var_type"] == expected


def test_numeric_factor_palette(make_frame: Callable) -> None:
    from plotnine import scale_color_manual

    df = make_frame({"y": [1, 2, 3]})
    palette = {1: "red", 2: "blue", 3: "green", "1": "black"}
    built = (
        ggplot(df, aes("y", "y", color="factor(y)"))
        + geom_point()
        + scale_color_manual(palette)
    ).build()
    scale = built.scales.get_scales("color")
    assert scale is not None
    assert list(scale.final_limits) == [1, 2, 3]
    assert built.layers[0].data["color"].to_list() == ["red", "blue", "green"]


def test_after_stat_replaces_categories_and_literals(
    make_frame: Callable,
) -> None:
    """
    Check that `after_stat` replaces colour keys and makes size scalable

    The palette maps string keys to black so that a lookup using the
    original labels is distinguishable from one using the integer keys.

    Parameters
    ----------
    make_frame :
        Construct the input data on the backend under test.
    """
    from numbers import Integral

    from plotnine import I, scale_color_manual, stage

    df = make_frame(
        {
            "k": [1, 2, 2, 3],
            "s": ["1", "2", "2", "3"],
            "y": [1, 2, 3, 4],
            "p": ["a", "b", "a", "b"],
        }
    )
    ordered = "factor(k, categories=[3, 2, 1], ordered=True)"
    strings = "factor(s, categories=['3', '2', '1'], ordered=True)"
    palette = {
        1: "red",
        2: "green",
        3: "blue",
        "1": "black",
        "2": "black",
        "3": "black",
    }
    built = (
        ggplot(df, aes(ordered, "y"))
        + facet_wrap("p", scales="free_x")
        + geom_point(
            aes(
                fill=ordered,
                color=stage(start=strings, after_stat="fill"),
                size=stage(start=I([2, 3, 4, 5]), after_stat="size"),
            )
        )
        + scale_color_manual(palette)
    ).build()

    scale = built.scales.get_scales("color")
    assert scale is not None
    limits = list(scale.final_limits)
    assert limits == [3, 2, 1]
    assert all(isinstance(key, Integral) for key in limits)
    data = built.layers[0].data.sort("y")
    assert data["color"].to_list() == ["red", "green", "green", "blue"]
    sizes = data["size"].to_list()
    assert [sizes[0], sizes[-1]] == pytest.approx([1, 6])


@pytest.mark.parametrize("explicit", [False, True])
def test_factor_stack_order(make_frame: Callable, explicit: bool) -> None:
    from plotnine import geom_col

    df = make_frame({"x": [1, 1], "y": [2, 3], "g": ["a", "b"]})
    expr = "factor(g, categories=['b', 'a'])"
    mapping = aes("x", "y", fill=expr)
    if explicit:
        mapping["group"] = expr
    built = (ggplot(df, mapping) + geom_col()).build()
    scale = built.scales.get_scales("fill")
    assert scale is not None
    assert list(scale.final_limits) == ["b", "a"]
    assert built.layers[0].data.select("group", "ymax").rows() == [
        (2, 2),
        (1, 5),
    ]


def test_pyarrow_ordered_dictionary() -> None:
    from plotnine import scale_color_ordinal

    g = pa.DictionaryArray.from_arrays(
        [1, 0, 1], ["b", "a", "c"], ordered=True
    )
    df = pa.table({"g": g, "y": [1, 2, 3]})
    built = (ggplot(df, aes("g", "y", color="g")) + geom_point()).build()
    scale = built.scales.get_scales("color")
    assert isinstance(scale, scale_color_ordinal)
    assert list(scale.final_limits) == ["b", "a", "c"]
    assert built.layers[0].data["x"].to_list() == [2, 1, 2]


def test_pyarrow_ordered_factor() -> None:
    from plotnine import scale_color_ordinal

    df = pa.table({"g": ["a", "b", "c"], "y": [1, 2, 3]})
    expr = "factor(g, categories=['b', 'a', 'c'], ordered=True)"
    built = (ggplot(df, aes(expr, "y", color=expr)) + geom_point()).build()
    assert built.layers[0].data["x"].to_list() == [2, 1, 3]
    assert list(built.layout.panel_params[0].x.labels) == ["b", "a", "c"]
    assert isinstance(built.scales.get_scales("color"), scale_color_ordinal)


@pytest.mark.parametrize("facet", [facet_wrap, facet_grid])
def test_missing_group_and_panel_keys(
    make_frame: Callable, facet: type[facet_wrap | facet_grid]
) -> None:
    df = make_frame({"x": [1, 2, 3, 4], "g": [None, 2.0, nan, 1.0]})
    p = ggplot(df, aes("x", "x", group="g")) + geom_point() + facet("g")
    built = p.build()
    layout = built.layout.layout
    assert layout["g"].to_numpy() == pytest.approx([1, 2, nan], nan_ok=True)
    assert layout["PANEL"].to_list() == [1, 2, 3]
    data = built.layers[0].data.sort("x")
    assert data["group"].to_list() == [3, 2, 3, 1]
    assert data["PANEL"].to_list() == [3, 2, 3, 1]


def test_missing_panel_shared_across_layers(make_frame: Callable) -> None:
    df = make_frame({"x": [1, 2], "a": ["A", "B"], "g": [1.0, nan]})
    other = make_frame({"x": [3, 4], "g": [None, 2.0]})
    p = (
        ggplot(df, aes("x", "x"))
        + geom_point()
        + geom_point(data=other)
        + facet_wrap(["a", "g"])
    )
    built = p.build()
    assert len(built.layout.layout) == 5
    first, second = built.layers
    assert first.data.sort("x")["PANEL"].to_list() == [1, 5]
    assert sorted(second.data.select("x", "PANEL").rows()) == [
        (3, 3),
        (3, 5),
        (4, 2),
        (4, 4),
    ]


@pytest.mark.parametrize("drop", [True, False])
@pytest.mark.parametrize("grid", [True, False])
def test_pyarrow_factor_panels(grid: bool, drop: bool) -> None:
    df = pa.table({"g": ["a", "b", "c", None], "x": [1, 2, 3, 4]})
    expr = "factor(g, categories=['b', 'a', 'c', 'd'], ordered=True)"
    facet = (
        facet_grid(cols=expr, drop=drop)
        if grid
        else facet_wrap(expr, drop=drop)
    )
    built = (ggplot(df, aes("x", "x")) + geom_point() + facet).build()
    levels = ["b", "a", "c"] if drop else ["b", "a", "c", "d"]
    assert built.layout.layout[expr].to_list() == [*levels, None]
    panels = built.layers[0].data.sort("x")["PANEL"].to_list()
    assert panels == [2, 1, 3, 4 if drop else 5]


def test_facet_expression_helpers(make_frame: Callable) -> None:
    df = make_frame({"g": ["a", "b", "a"], "y": [1, 1, 2]})
    for expr in ("factor(g, categories=['b', 'a'])", "reorder(g, y)"):
        p = ggplot(df, aes("y", "y")) + geom_point() + facet_wrap(expr)
        p.draw_test()  # pyright: ignore[reportAttributeAccessIssue]
        assert p.built.layout.layout[expr].to_list() == ["b", "a"]
