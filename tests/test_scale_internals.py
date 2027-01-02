import warnings
from datetime import datetime, timedelta

import numpy as np
import numpy.testing as npt
import pandas as pd
import pytest

import plotnine as p9
from plotnine import (
    aes,
    annotate,
    element_text,
    expand_limits,
    facet_wrap,
    geom_bar,
    geom_col,
    geom_point,
    ggplot,
    lims,
    theme,
)
from plotnine.exceptions import PlotnineError, PlotnineWarning
from plotnine.scales import (
    scale_color,
    scale_color_manual,
    scale_identity,
    scale_manual,
    scale_size_manual,
    scale_xy,
)
from plotnine.scales.scale_alpha import (
    scale_alpha_continuous,
    scale_alpha_discrete,
)
from plotnine.scales.scale_linetype import (
    scale_linetype_continuous,
    scale_linetype_discrete,
)
from plotnine.scales.scale_shape import (
    scale_shape_continuous,
    scale_shape_discrete,
)
from plotnine.scales.scale_size import (
    scale_size_area,
    scale_size_continuous,
    scale_size_datetime,
    scale_size_discrete,
    scale_size_radius,
)
from plotnine.scales.scale_xy import (
    scale_x_continuous,
    scale_x_datetime,
    scale_x_discrete,
    scale_x_log10,
    scale_y_continuous,
    scale_y_log10,
)
from plotnine.scales.scales import Scales, make_scale

from .data import DataFrame, categorical

PANDAS_LT_3 = Version(pd.__version__) < Version("3.0")


# test palettes
def test_discrete_color_palettes():
    def _assert_all_colors(colors, n, m=0):
        """
        Make sure the first n elements of colors
        are rgb hex strings. And that the last
        m elements are None
        """
        assert len(colors) == n + m
        assert all(c.startswith("#") for c in colors[:n])
        if m > 0:
            assert all(c is None for c in colors[-m:])

    sc = scale_color

    s = sc.scale_color_hue()
    colors = s.palette(5)
    _assert_all_colors(colors, 5)

    s = sc.scale_color_grey()
    colors = s.palette(5)
    _assert_all_colors(colors, 5)

    # sequential palettes have a maximum of 9 colors
    s = sc.scale_color_brewer(type="seq")
    colors = s.palette(5)
    _assert_all_colors(colors, 5)

    s = sc.scale_color_brewer(type="seq")
    colors = s.palette(9)
    _assert_all_colors(colors, 9)

    s = sc.scale_color_brewer(type="seq")
    with pytest.warns(UserWarning):  # upstream warning
        colors = s.palette(15)
    _assert_all_colors(colors, 9, 6)

    # diverging palettes have a maximum of 11 colors
    s = sc.scale_color_brewer(type="div")
    colors = s.palette(5)
    _assert_all_colors(colors, 5)

    s = sc.scale_color_brewer(type="div")
    colors = s.palette(11)
    _assert_all_colors(colors, 11)

    s = sc.scale_color_brewer(type="div")
    with pytest.warns(UserWarning):  # upstream warning
        colors = s.palette(21)
    _assert_all_colors(colors, 11, 10)

    # qualitative have varying maximum colors
    s = sc.scale_color_brewer(type="qual")
    colors = s.palette(5)
    _assert_all_colors(colors, 5)

    s = sc.scale_color_brewer(type="qual", palette="Accent")
    with pytest.warns(UserWarning):  # upstream warning
        colors = s.palette(12)
    _assert_all_colors(colors, 8, 4)

    s = sc.scale_color_brewer(type="qual", palette="Set3")
    with pytest.warns(UserWarning):  # upstream warning
        colors = s.palette(15)
    _assert_all_colors(colors, 12, 3)


def test_continuous_color_palettes():
    alpha = 0.6
    alphas = [0.1, 0.9, 0.32, 1.0, 0.65]
    colors1 = ["#000000", "#11BB20"]
    colors2 = ["#000000", "#003399", "#42BF63", "#191141"]
    sc = scale_color

    def _assert(cscale):
        """
        Make color scale palette returns a single color when
        passed a scalar and multiple colors when
        passed a list
        """
        color = cscale.palette(alpha)
        assert color[0][0] == "#"

        colors = cscale.palette(alphas)
        assert all(c[0] == "#" for c in colors)

    s = sc.scale_color_gradient()
    _assert(s)

    s = sc.scale_color_gradient2()
    _assert(s)

    s = sc.scale_color_gradientn(colors1)
    _assert(s)

    s = sc.scale_color_gradientn(colors2)
    _assert(s)

    s = sc.scale_color_distiller(type="seq")
    _assert(s)

    s = sc.scale_color_distiller(type="div")
    _assert(s)

    with pytest.warns(PlotnineWarning):
        s = sc.scale_color_distiller(type="qual")
    _assert(s)


def test_brewer_palette_names_determine_type():
    sc = scale_color

    # A name determines its type, while an explicit type remains relevant for
    # numeric palettes.
    s = sc.scale_color_brewer(palette="Set2")
    assert all(c.startswith("#") for c in s.palette(3))

    s = sc.scale_color_brewer(type="qual", palette="Blues")
    assert all(c.startswith("#") for c in s.palette(3))

    with pytest.raises(ValueError):
        sc.scale_color_brewer(palette="Sett2")

    # Named and explicit qualitative palettes produce the same warning because
    # both interpolate a qualitative palette.
    with pytest.warns(PlotnineWarning):
        sc.scale_color_distiller(palette="Set2")


def test_color_aliases():
    # American and British names should refer to the same scales
    names = (
        (s, s.replace("color", "colour"))
        for s in dir(scale_color)
        if s.startswith("scale_color")
    )

    for us, uk in names:
        uk_scale = getattr(scale_color, uk)
        assert "alias of" in uk_scale.__doc__


def test_fill_scale_aesthetics():
    for name in scale_color.__dict__:
        if name.startswith("scale_fill"):
            scale = getattr(scale_color, name)
            assert scale._aesthetics == ["fill"]


def test_linetype_palettes():
    N = 4  # distinct linetypes
    s = scale_linetype_discrete()
    items = s.palette(N)
    assert len(items) == N
    assert all(isinstance(x, str) for x in items)

    # Exceeding the default linetype capacity is an error rather than
    # returning unusable line patterns that fail later during rendering.
    with pytest.raises(
        PlotnineError, match="at most 4 categories.*9 were requested"
    ):
        s.palette(N + 5)

    with pytest.raises(PlotnineError):
        s = scale_linetype_continuous()


def test_shape_palettes():
    N = 10  # distinct shapes
    s = scale_shape_discrete()
    items = s.palette(N)
    assert len(items) == N
    assert all(isinstance(x, str) for x in items)

    with pytest.warns(UserWarning):
        # More values than palette has
        items = s.palette(N + 5)
        assert all(isinstance(x, str) for x in items[:N])

    with pytest.raises(PlotnineError):
        scale_shape_continuous()

    # Unfilled
    N = 14
    values = list(range(14))
    s = scale_shape_discrete(unfilled=True)
    items = s.map(values, limits=values)
    assert len(items) == N
    assert not all(isinstance(x, str) for x in items)


def test_size_palette():
    with pytest.warns(PlotnineWarning):
        # Warns against a discrete size scale
        s = scale_size_discrete()
        items = s.palette(9)
        assert len(items) == 9

    s = scale_size_continuous(range=(1, 6))
    frac = 0.5
    value = s.palette(frac**2)
    assert value == (1 + 6) * frac

    # Just test that they work
    s = scale_size_area(max_size=6)
    s.palette(frac**2)

    s = scale_size_radius(range=(1, 6))
    s.palette(frac**2)


def test_size_datetime_arguments():
    # Every initialisation-only argument is checked, not just `range`. They
    # reach the scale by position, so one of them landing in the wrong
    # parameter leaves the others correct and the mistake invisible.
    s = scale_size_datetime(
        date_breaks="1 year",
        date_labels="%Y",
        date_minor_breaks="1 month",
        range=(2, 10),
    )
    npt.assert_allclose(s.palette([0.0, 1.0]), [2.0, 10.0])
    assert callable(s.breaks)
    assert callable(s.labels)
    assert callable(s.minor_breaks)

    s = scale_size_datetime()
    npt.assert_allclose(s.palette([0.0, 1.0]), [1.0, 6.0])
    assert s.breaks is True
    assert s.labels is True
    assert s.minor_breaks is True


def test_scale_identity():
    def is_identity_scale(name):
        return name.startswith("scale_") and name.endswith("_identity")

    for name in scale_identity.__dict__:
        if is_identity_scale(name):
            s = getattr(scale_identity, name)()
            assert s.map([1, 2, 3]) == [1, 2, 3]


def test_scale_manual():
    def is_manual_scale(name):
        return name.startswith("scale_") and name.endswith("_manual")

    manual_scales = [
        getattr(scale_manual, name)
        for name in scale_manual.__dict__
        if is_manual_scale(name)
    ]

    values = [1, 2, 3, 4, 5]
    for _scale in manual_scales:
        s = _scale(values)
        assert s.palette(2) == values
        assert s.palette(len(values)) == values
        with pytest.warns(PlotnineWarning):
            s.palette(len(values) + 1)

    values = {"A": "red", "B": "violet", "C": "blue"}
    sc1 = scale_manual.scale_color_manual(values)
    sc2 = scale_color_manual(values, breaks=["B", "A", "C"])
    sc1.train(["A", "B", "C"])
    sc2.train(["A", "B", "C"])
    assert sc1.palette(3) == values
    assert sc1.view().labels == ["A", "B", "C"]
    assert sc2.view().labels == ["B", "A", "C"]

    # Breaks are matched with values
    sc1 = scale_manual.scale_color_manual(
        breaks=[True, False], values=["blue", "red"]
    )
    sc2 = scale_manual.scale_color_manual(
        breaks=[True, False], values=["red", "blue"]
    )
    assert sc1.map([True, False, True, False]) == ["blue", "red"] * 2
    assert sc2.map([True, False, True, False]) == ["red", "blue"] * 2


def test_alpha_palette():
    with pytest.warns(PlotnineWarning):
        s = scale_alpha_discrete()
        items = s.palette(9)
        assert len(items) == 9

    s = scale_alpha_continuous(range=(0.1, 1))
    value = s.palette(0.5)
    assert value == (0.1 + 1) / 2.0


def test_xy_limits():
    lst = [1, 2, 3]
    arr = np.array(lst)
    series = pd.Series(lst)
    s1 = scale_x_discrete(limits=lst)
    s2 = scale_x_discrete(limits=arr)
    s3 = scale_x_discrete(limits=series)
    assert all(s2.final_limits == s1.final_limits)
    assert all(s3.final_limits == s1.final_limits)


def test_setting_limits():
    lst = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10]

    s = scale_x_continuous()
    s.train(lst)
    assert s.final_limits == (1, 10)

    s = scale_x_continuous(limits=(3, 7))
    s.train(lst)
    assert s.final_limits == (3, 7)

    s = scale_x_continuous(limits=(3, None))
    s.train(lst)
    assert s.final_limits == (3, 10)

    s = scale_x_continuous(limits=(None, 7))
    s.train(lst)
    assert s.final_limits == (1, 7)

    s = scale_color.scale_color_hue(limits=tuple("abcdefg"))
    s.train(["a", "b", "a"])
    assert s.final_limits == tuple("abcdefg")


@pytest.mark.parametrize(
    ("mapping", "levels"),
    [("g", ["b", "a"]), ("g", ["b"]), ("factor(x)", [2, 1])],
)
def test_hatch_limits(mapping: str, levels: list[str] | list[int]) -> None:
    data = DataFrame({"x": [1, 2, 3], "g": ["a", "b", "c"]})
    p = ggplot(data, aes("x", y=1, hatch=mapping)) + lims(hatch=levels)
    scale = (p + geom_col()).build().scales.get_scales("hatch")
    assert scale is not None and scale.get_breaks() == levels


def test_discrete_xy_scale_limits():
    lst = list("abcd")
    x = pd.Series(pd.Categorical(lst, ordered=True))

    s = scale_x_discrete()
    s.train(x)
    assert s.final_limits == lst

    s = scale_x_discrete(limits=reversed)
    s.train(x)
    assert s.final_limits == lst[::-1]


def test_discrete_xy_scale_drop_limits():
    data = DataFrame(
        {"x": list("aaaabbbbccccddd"), "c": list("112312231233123")}
    )

    p = (
        ggplot(data)
        + geom_bar(aes(x="x", fill="c"))
        + scale_x_discrete(limits=list("abc"))
    )
    with pytest.warns(PlotnineWarning):
        assert p == "discrete_xy_scale_drop_limits"


def test_setting_limits_transformed() -> None:
    lst = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10]

    s = scale_y_continuous(trans="log10")
    s.train(s.transform(lst))
    assert s.final_limits == (0, 1)

    s = scale_y_continuous(trans="log10", limits=[2, 7])
    s.train(s.transform(lst))
    assert s.final_limits == (np.log10(2), np.log10(7))

    s = scale_y_continuous(trans="log10", limits=[2, None])
    s.train(s.transform(lst))
    assert s.final_limits == (np.log10(2), np.log10(10))

    s = scale_y_continuous(trans="log10", limits=[None, 7])
    s.train(s.transform(lst))
    assert s.final_limits == (np.log10(1), np.log10(7))


def test_scale_continuous_limits_as_function():
    def reverse(x):
        return tuple(reversed(x))

    x = [1, 2, 3, 4]
    sc1 = scale_x_continuous()
    sc2 = scale_x_continuous(limits=reverse)
    sc1.train(x)
    sc2.train(x)
    assert sc1.final_limits == sc2.final_limits[::-1]


def test_scale_discrete_limits_as_function():
    def reverse(x):
        return list(reversed(x))

    x = ["a", "b", "c", "d"]
    sc1 = scale_color.scale_color_discrete()
    sc2 = scale_color.scale_color_discrete(limits=reverse)
    sc1.train(x)
    sc2.train(x)
    assert sc1.final_limits == sc2.final_limits[::-1]


def test_minor_breaks():
    n = 10
    x = np.arange(n)

    # Default
    s = scale_x_continuous()
    s.train(x)
    breaks = s.get_breaks()
    minor_breaks = s.get_minor_breaks(breaks)
    expected_minor_breaks = (breaks[:-1] + breaks[1:]) / 2
    assert np.allclose(minor_breaks, expected_minor_breaks, rtol=1e-12)

    # List
    expected_minor_breaks = [2, 4, 6, 8]
    s = scale_x_continuous(minor_breaks=expected_minor_breaks)
    s.train(x)
    breaks = s.get_breaks()
    minor_breaks = s.get_minor_breaks(breaks)
    assert np.allclose(minor_breaks, expected_minor_breaks, rtol=1e-12)

    # Callable
    def func(limits):
        return np.linspace(limits[0], limits[1], n)

    s = scale_x_continuous(minor_breaks=func)
    s.train(x)
    breaks = s.get_breaks()
    minor_breaks = s.get_minor_breaks(breaks)
    _breaks = set(breaks)
    expected_minor_breaks = [x for x in np.arange(n) if x not in _breaks]
    assert np.allclose(minor_breaks, expected_minor_breaks, rtol=1e-12)
    assert not (_breaks & set(minor_breaks))

    # Number of minor breaks
    s = scale_x_continuous(limits=[0, 20], minor_breaks=3)
    minor_breaks = s.get_minor_breaks(major=[0, 10, 20])
    expected_minor_breaks = [2.5, 5, 7.5, 12.5, 15, 17.5]
    assert np.allclose(minor_breaks, expected_minor_breaks, rtol=1e-12)


def test_minor_breaks_trans():
    limits = (1, 100)

    breaks = np.array([1, 10, 100])
    breaks_transformed = np.log10(breaks)

    minor_breaks = np.hstack([np.arange(2, 9), np.arange(20, 90, 10)])
    minor_breaks_transformed = np.log10(minor_breaks)

    s = scale_x_log10(breaks=breaks, minor_breaks=minor_breaks, limits=limits)

    npt.assert_array_equal(s.get_breaks(), breaks_transformed)

    npt.assert_array_equal(s.get_minor_breaks(None), minor_breaks_transformed)


def test_expand_limits():
    data = DataFrame({"x": range(5, 11), "y": range(5, 11)})
    p = ggplot(data, aes("x", "y")) + geom_point() + expand_limits(y=(0, None))
    assert p == "expand_limits"


def test_bool_mapping():
    data = DataFrame({"x": [1, 2, 3], "y": [True, False, False]})
    p = ggplot(data, aes("x", "y")) + geom_point()
    assert p == "bool_mapping"


def test_make_scale_and_datetimes():
    def correct_scale(scale, name):
        return scale.__class__.__name__ == name

    # cpython
    x = pd.Series([datetime(year, 1, 1) for year in [2010, 2026, 2015]])

    assert correct_scale(make_scale("x", x), "scale_x_datetime")
    assert correct_scale(make_scale("color", x), "scale_color_datetime")
    assert correct_scale(make_scale("fill", x), "scale_fill_datetime")
    assert correct_scale(make_scale("size", x), "scale_size_datetime")
    assert correct_scale(make_scale("alpha", x), "scale_alpha_datetime")

    # numpy
    x = pd.Series([np.datetime64(i * 10, "D") for i in range(1, 10)])
    assert correct_scale(make_scale("x", x), "scale_x_datetime")
    assert correct_scale(make_scale("color", x), "scale_color_datetime")
    assert correct_scale(make_scale("fill", x), "scale_fill_datetime")
    assert correct_scale(make_scale("size", x), "scale_size_datetime")
    assert correct_scale(make_scale("alpha", x), "scale_alpha_datetime")


def test_scale_continuous_breaks():
    x = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10]
    breaks = [2, 4, 6, 8, 10]

    # Array breaks should not trip up the conditional checks
    s1 = scale_x_continuous(breaks=breaks, limits=(1, 10))
    s2 = scale_x_continuous(breaks=np.array(breaks), limits=(1, 10))
    s1.train(x)
    s2.train(x)
    assert list(s1.get_breaks()) == list(s2.get_breaks())


def test_no_scale_continuous_breaks():
    x = list(range(2, 12))
    sc1 = scale_x_continuous(breaks=False)
    sc1.train(x)
    assert not sc1.get_breaks()
    assert not sc1.get_labels()

    sc2 = scale_x_continuous(breaks=None)
    sc2.train(x)
    assert not sc2.get_breaks()
    assert not sc2.get_labels()


def test_scale_discrete_breaks():
    x = pd.Series(list("abccdefe"))
    breaks = list("ace")

    sc1 = scale_x_discrete(breaks=breaks)
    sc2 = scale_x_discrete(limits=breaks)
    sc1.train(x)
    sc2.train(x)
    assert list(sc1.get_breaks()) == list(sc2.get_breaks())


def test_no_scale_discrete_breaks():
    x = pd.Series(list("abccdefe"))

    # Array breaks should not trip up the conditional checks
    sc1 = scale_x_discrete(breaks=False)
    sc1.train(x)
    assert not sc1.get_breaks()
    assert not sc1.get_labels()

    sc2 = scale_x_discrete(breaks=None)
    sc2.train(x)
    assert not sc2.get_breaks()
    assert not sc2.get_labels()


def test_scale_without_a_mapping():
    data = DataFrame(
        {
            "x": [1, 2, 3],
        }
    )
    p = (
        ggplot(data, aes("x", "x"))
        + geom_point()
        + scale_color.scale_color_continuous()
    )
    with pytest.warns(PlotnineWarning):
        p.draw_test()


def test_scale_discrete_mapping_nulls():
    a = np.array([1, 2, 3], dtype=object)

    sc = scale_size_manual([1, 2, 3, 4, 5])
    sc.train(a)
    res = sc.map([1, 2, 3])
    expected = np.array([1, 2, 3])
    npt.assert_array_equal(res, expected)

    sc = scale_size_manual([1, None, 3, 4, 5])
    sc.train(a)
    res = sc.map([1, 2, 3])
    expected = np.array([1, np.nan, 3])
    assert res[0] == expected[0]
    assert all(np.isnan([res[1], expected[1]]))
    assert res[2] == expected[2]


@pytest.mark.parametrize("dtype", ["float32", "int8", "int16", "int32"])
def test_continuous_position_limits(dtype: str) -> None:
    x = np.array([0, 1, 2], dtype=dtype)
    scale = scale_x_continuous()
    npt.assert_array_equal(scale.map(x, (-1, 3)), x)
    npt.assert_array_equal(scale.map(x, (-1, 1)), [0, 1, np.nan])


def test_scale_continuous_mapping_nulls():
    # Handling of nans
    sc = scale_color.scale_fill_gradient("yellow", "blue", na_value="green")
    sc.train([1, 10])
    res = sc.map([1, 5, np.nan, 10])
    assert res[2] == "green"


def test_multiple_aesthetics():
    data = DataFrame({"x": [1, 2, 3], "y": [-1, -2, -3]})
    p = (
        ggplot(data, aes("x", "x", color="factor(x)", fill="factor(y)"))
        + geom_point(size=9, stroke=2)
        + scale_color.scale_color_brewer(
            type="qual", palette=1, aesthetics=["fill", "color"]
        )
    )
    assert p == "multiple_aesthetics"


def test_missing_manual_dict_aesthetic():
    data = DataFrame(
        {"x": range(15), "y": range(15), "c": np.repeat(list("ABC"), 5)}
    )

    values = {"A": "red", "B": "violet", "D": "blue"}

    p = (
        ggplot(data, aes("x", "y", color="c"))
        + geom_point(size=3)
        + scale_manual.scale_color_manual(values)
    )
    assert p == "missing_manual_dict_aesthetic"


@pytest.mark.parametrize("later", [["b"], ["b", None]])
def test_missing_colour_across_layers(later: list[str | None]) -> None:
    first = DataFrame({"k": ["a", None]})
    second = DataFrame({"k": later})
    p = (
        ggplot(first, aes(x=1, y=1, color="k"))
        + geom_point()
        + geom_point(data=second)
    )
    built = p.build()
    colours = [layer.data["color"].to_list() for layer in built.layers]
    a, missing = colours[0]
    scale = built.scales.get_scales("color")
    assert scale is not None and missing == scale.na_value
    assert list(scale.final_limits[:2]) == ["a", "b"]
    assert len({a, colours[1][0], missing}) == 3
    if len(later) == 2:
        assert colours[1][1] == missing


def test_unmatched_discrete_positions() -> None:
    scale = scale_x_discrete()
    x = pd.Series(["outside", None], dtype=object)
    positions = scale.map(x, ["a", "b", np.nan])
    npt.assert_array_equal(positions, [np.nan, 3])


def test_missing_data_discrete_scale():
    data = DataFrame({"a": [1, 2, 3], "b": ["a", "b", None]})

    p = ggplot(data, aes("a", "a")) + geom_point(
        aes(fill="b"), stroke=0, size=10
    )
    assert p == "missing_data_discrete_scale"


def test_missing_data_discrete_position_scale():
    data = DataFrame({"a": [1, 2, 3], "b": ["a", "b", None]})

    # The missing data is not removed
    p = ggplot(data, aes("a", "b")) + geom_point(
        aes(fill="b"), stroke=0, size=10
    )
    assert p == "missing_data_discrete_position_scale"


@pytest.mark.parametrize("dtype", [None, object, "string", "category"])
def test_missing_data_discrete_position_scale_dtypes(dtype):
    # None, NaN and pd.NA all map to the position of the missing value
    x = pd.Series(["a", "b", None, "b"], dtype=dtype)
    sc = scale_x_discrete()
    sc.train(x)
    assert sc.map(x) == [1, 2, 3, 2]


data = pd.DataFrame(
    {"x": range(4), "y": range(4), "w": list("wxyz"), "z": list("abcd")}
)

# Order of legend
# The precedence is driven by
# 1. The order in which the scales are added
# 2. Order of aesthetics in the local (geom) aes calls
# 2. Order of aesthetics in the global (ggplot)  aes calls


def test_legend_ordering_global_aethetics_1():
    # 1. color
    # 2. shape
    p = ggplot(data) + aes("x", "y", color="w", shape="z") + geom_point(size=5)

    assert p == "legend_ordering_global_aesthetics_1"


def test_legend_ordering_global_aesthetics_2():
    # 1. shape
    # 2. color
    p = ggplot(data) + aes("x", "y", shape="z", color="w") + geom_point(size=5)

    assert p == "legend_ordering_global_aesthetics_2"


def test_legend_ordering_local_aethetics_1():
    # 1. color
    # 2. shape
    p = (
        ggplot(data)
        + aes("x", "y")
        + geom_point(aes(color="w", shape="z"), size=5)
    )

    assert p == "legend_ordering_local_aesthetics_1"


def test_legend_ordering_local_aethetics_2():
    # 1. shape
    # 2. color
    p = (
        ggplot(data)
        + aes("x", "y")
        + geom_point(aes(shape="z", color="w"), size=5)
    )

    assert p == "legend_ordering_local_aesthetics_2"


def test_legend_ordering_mixed_scope_aesthetics():
    # The local(geom) aesthetics come first.
    # 1. color
    # 2. shape
    p = (
        ggplot(data)
        + aes("x", "y", shape="z")
        + geom_point(aes(color="w"), size=5)
    )

    assert p == "legend_ordering_mixed_scope_aesthetics"


def test_legend_ordering_added_scales():
    # The first added scale comes first
    # 1. color
    # 2. shape
    p = (
        ggplot(data)
        + aes("x", "y")
        + geom_point(aes(shape="z", color="w"), size=5)
        + scale_color.scale_color_discrete()
    )

    assert p == "legend_ordering_added_scales"


def test_legend_ordering_with_identity_scale():
    data = DataFrame(
        {
            "x": [1, 2, 3, 4],
            "y": [1, 2, 3, 4],
            "color": ["blue", "blue", "red", "red"],
        }
    )

    p = (
        ggplot(data, aes("x", "y", color="color"))
        + geom_point()
        + p9.scale_color_identity(
            breaks=["red", "blue"], labels=["Red", "Blue"], guide="legend"
        )
    )

    assert p == "test_legend_ordering_with_identity_scale"


def test_breaks_and_labels_outside_of_limits():
    data = DataFrame({"x": range(5, 11), "y": range(5, 11)})
    p = (
        ggplot(data, aes("x", "y"))
        + geom_point()
        + scale_x_continuous(
            limits=[7, 9.5],
            breaks=[1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11],
            labels=[
                "one",
                "two",
                "three",
                "four",
                "five",
                "six",
                "seven",
                "eight",
                "nine",
                "ten",
                "eleven",
            ],
        )
    )
    with pytest.warns(PlotnineWarning):
        assert p == "breaks_and_labels_outside_of_limits"


def test_changing_scale_transform():
    # No warning
    with warnings.catch_warnings(record=True) as record:
        scale_x_continuous(trans="reverse")
        scale_xy.scale_x_reverse(trans="reverse")
        scale_xy.scale_x_log10(trans="log10")
        assert not record, "Issued an unexpected warning"

    # Warnings
    with pytest.warns(PlotnineWarning):
        scale_xy.scale_x_reverse(trans="log10")

    with pytest.warns(PlotnineWarning):
        scale_xy.scale_x_datetime(trans="identity")


def test_datetime_scale_limits():
    n = 6

    data = DataFrame(
        {
            "x": [datetime(x, 1, 1) for x in range(2000, 2000 + n)],
            "y": range(n),
        }
    )

    p = (
        ggplot(data, aes("x", "y"))
        + geom_point()
        + lims(x=[datetime(2000, 1, 1), datetime(2007, 1, 1)])
        + theme(axis_text_x=element_text(angle=45))
    )

    assert p == "datetime_scale_limits"


def test_datetime_scale_expansion():
    n = 6

    data = DataFrame(
        {
            "x": [datetime(x, 1, 1) for x in range(2000, 2000 + n)],
            "y": range(n),
        }
    )

    p = (
        ggplot(data, aes("x", "y"))
        + geom_point()
        + scale_x_datetime(expand=(0, timedelta(days=60)))
    )

    assert p == "datetime_scale_expansion"


def test_ordinal_scale():
    data = DataFrame(
        {"x": categorical(list("abcd"), ordered=True), "y": [1, 2, 3, 4]}
    )

    p = ggplot(data) + aes("x", "y", color="-y", fill="x") + geom_col(size=4)

    assert p == "ordinal_scale"


def test_layer_with_only_infs():
    data = DataFrame({"x": ["a", "b"]})
    p = (
        ggplot(data, aes("x", "x"))
        + annotate(
            "rect",
            xmin=-np.inf,
            xmax=np.inf,
            ymin=-np.inf,
            ymax=np.inf,
            fill="black",
            alpha=0.25,
        )
        + geom_point(color="red", size=3)
    )
    built = p.build()
    assert isinstance(built.scales.get_scales("x"), scale_x_discrete)


def test_discrete_scale_exceeding_maximum_number_of_values():
    data = DataFrame(
        {
            # not that it's the second c that triggered a bug
            # in scale_discrete.map
            "x": categorical(["c", "a", "c", "b", "c"]),
            "y": [0, 1, 2, 2, 3],
        }
    )
    p = (
        ggplot(data, aes("x", "y", color="x", shape="x"))
        + geom_point()
        + scale_color_manual(["red", "blue"])
    )
    with pytest.warns(PlotnineWarning):
        p.draw_test()


def test_discrete_scale_for_empty_layer():
    # Ref: https://github.com/has2k1/plotnine/issues/647
    data1 = DataFrame({"x": list("abc"), "y": [1, 2, 3], "g": list("AAA")})

    data2 = DataFrame({"x": list("abc"), "y": [4, 5, 6], "g": list("AAB")})

    p = (
        ggplot(aes("x", "y"))
        + geom_point(data1)
        + geom_point(data2)
        + facet_wrap("g", scales="free_x")
    )

    p.draw_test()


def test_transform_aes_defaults_and_params():
    data = DataFrame({"x": range(5), "y": 10 ** np.arange(5)})
    # Another set of points that should be inline with the first set
    # both with and without the scale_y_log10.
    data2 = DataFrame({"x": [3.2, 3.4, 3.6, 3.8]})
    yparam = list(10 ** data2["x"])

    p = (
        ggplot(data, aes("x", "y"))
        + geom_point()
        + geom_point(data=data2, y=yparam, color="red")
        + scale_y_log10()
    )
    assert p == "transform_aes_defaults_and_params"


def test_transform_datetime_aes_param():
    data = DataFrame(
        {"x": range(5), "y": [datetime(2024, i, 1) for i in range(1, 6)]}
    )
    yparam: list[datetime] = list(data["y"] + timedelta(days=30))

    p = (
        ggplot(data, aes("x", "y"))
        + geom_point()
        + geom_point(y=yparam, color="red")
    )
    assert p == "transform_datetime_aes_param"


def test_position_invalid_for_aesthetic():
    with pytest.raises(PlotnineError):
        scale_x_continuous(position="left")  # pyright: ignore[reportArgumentType]
    with pytest.raises(PlotnineError):
        scale_y_continuous(position="bottom")  # pyright: ignore[reportArgumentType]
    with pytest.raises(PlotnineError):
        scale_x_continuous(position="middle")  # pyright: ignore[reportArgumentType]


def test_scales_axis_positions():
    # No position scales -> defaults
    assert Scales().axis_positions == ("bottom", "left")

    # Explicit sides are read from the scales
    s = Scales(
        [
            scale_x_continuous(position="top"),
            scale_y_continuous(position="right"),
        ]
    )
    assert s.axis_positions == ("top", "right")


@pytest.mark.parametrize(
    "limits", [[np.nan, "a", "b"], ["a", np.nan, "b"], ["a", "b", np.nan]]
)
def test_manual_colour_with_unmatched_and_missing_levels(
    limits: list[str | float],
) -> None:
    data = DataFrame({"x": range(4), "g": ["a", "b", "c", None]})
    p = (
        ggplot(data, aes("x", "x", color="g"))
        + geom_point()
        + scale_color_manual(
            values=["red", "blue"],
            limits=limits,  # pyright: ignore[reportArgumentType]
            na_value="grey",
        )
    )
    assert list(p.layer_data()["color"]) == ["red", "blue", "grey", "grey"]
