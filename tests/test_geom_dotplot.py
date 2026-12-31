import narwhals as nw
import pytest

from plotnine import aes, geom_dotplot, ggplot, stat_bindot

from .data import DataFrame

data = DataFrame({"x": [1, 2, 2, 3, 3, 3, 4, 4, 4, 4]})


def test_dotdensity():
    p = ggplot(data, aes("x")) + geom_dotplot(bins=15)

    assert p == "dotdensity"


def test_histodot():
    p = ggplot(data, aes("x")) + geom_dotplot(bins=15, method="histodot")

    assert p == "histodot"


def test_stackratio():
    p = ggplot(data, aes("x")) + geom_dotplot(bins=15, stackratio=0.75)

    assert p == "stackratio"


def test_binaxis_y():
    p = ggplot(data, aes("x", "x")) + geom_dotplot(bins=15, binaxis="y")

    assert p == "binaxis_y"


def test_stackdir_down():
    p = ggplot(data, aes("x")) + geom_dotplot(bins=15, stackdir="down")

    assert p == "stackdir_down"


def test_stackdir_center():
    p = ggplot(data, aes("x")) + geom_dotplot(bins=15, stackdir="center")

    assert p == "stackdir_center"


def test_stackdir_centerwhole():
    p = ggplot(data, aes("x")) + geom_dotplot(bins=15, stackdir="centerwhole")

    assert p == "stackdir_centerwhole"


def test_binaxis_y_binpositions_all():
    # The y values are not sorted, stat_bindot sorts them before
    # assigning the bins found across all the groups. The counts
    # must remain with the right group and bin center.
    data = DataFrame(
        {
            "g": list("abababbaba"),
            "y": [4, 1, 3, 2, 4, 3, 4, 2, 3, 4],
        }
    )
    p = ggplot(data, aes("g", "y")) + stat_bindot(
        binaxis="y",
        binpositions="all",
        binwidth=1,
        geom="point",
    )
    ldata = nw.from_native(p.layer_data())
    result = {
        (group, y): count
        for group, y, count in ldata.select("group", "y", "count").iter_rows()
    }

    assert result == {
        (1, 2): 1,
        (1, 3): 1,
        (1, 4): 3,
        (2, 1): 1,
        (2, 2): 1,
        (2, 3): 2,
        (2, 4): 1,
    }


def test_drop():
    # Points with zero weight create empty bins
    data = DataFrame(
        {
            "x": [4, 1, 3, 2, 4, 3, 4, 2, 3, 4],
            "w": [1, 0, 1, 0, 1, 1, 1, 0, 1, 1],
        }
    )
    p = ggplot(data, aes("x", weight="w"))
    kwargs = {"binwidth": 1, "geom": "point"}

    ldata = (p + stat_bindot(drop=False, **kwargs)).layer_data()
    assert list(ldata["x"]) == [1, 2, 3, 4]
    assert list(ldata["count"]) == [0, 0, 3, 4]

    ldata = (p + stat_bindot(drop=True, **kwargs)).layer_data()
    assert list(ldata["x"]) == [3, 4]
    assert list(ldata["count"]) == [3, 4]
    assert list(ldata["ncount"]) == [0.75, 1]


class TestGrouping:
    data = DataFrame(
        {
            "x": [1, 2, 2, 3, 3, 3, 4, 4, 4, 4],
            "g": [1, 2, 22, 3, 33, 333, 4, 44, 444, 4444],
        }
    )

    p = ggplot(data, aes("x", "x", fill="factor(g)", color="factor(g)"))

    def test_group_basic(self):
        p = self.p + geom_dotplot(bins=15)

        assert p == "group_basic"

    def test_group_binpositions_all(self):
        p = self.p + geom_dotplot(bins=15, binpositions="all")

        assert p == "group_basic"  # Yes same as above

    def test_group_stackgroups(self):
        p = self.p + geom_dotplot(
            bins=15, binpositions="all", stackgroups=True
        )

        assert p == "group_stackgroups"

    @pytest.mark.skip(
        "Broken: geom_dotplot needs to account for the aspect ratio of "
        "the axes after the layout manager has run."
    )
    def test_group_stackgroups_binaxis_y(self):
        p = self.p + geom_dotplot(
            bins=15, binpositions="all", stackgroups=True, binaxis="y"
        )

        assert p == "group_stackgroups_binaxis_y"


@pytest.mark.parametrize("options", [{}, {"bins": 3}, {"binwidth": 0.5}])
def test_histodot_breaks(options: dict) -> None:
    data = DataFrame({"x": [0.5, 1.5]})
    p = ggplot(data, aes("x")) + stat_bindot(
        method="histodot", geom="point", breaks=[0, 1, 3], **options
    )
    out = nw.from_native(p.layer_data())
    assert out.select("x", "width", "count").rows() == [(0.5, 1, 1), (2, 2, 1)]


def test_histodot_left_closed_includes_last_break() -> None:
    data = DataFrame({"x": [0, 1, 1, 2, 2, 2]})
    p = ggplot(data, aes("x")) + stat_bindot(
        method="histodot", geom="point", breaks=[0, 1, 2], right=False
    )
    assert list(p.layer_data()["count"]) == [1, 5]


def test_histodot_y_breaks() -> None:
    from plotnine import scale_y_log10

    data = DataFrame({"x": [1, 1], "y": [5, 50]})
    p = (
        ggplot(data, aes("x", "y"))
        + stat_bindot(
            method="histodot", geom="point", binaxis="y", breaks=[1, 10, 1000]
        )
        + scale_y_log10()
    )
    built = p.build()
    assert built.layout.panel_params[0].x.limits == (1, 1)
    out = built.layers[0].data
    assert out.select("y", "binwidth", "count").rows() == [
        (0.5, 1, 1),
        (2, 2, 1),
    ]


def test_tied_weights_across_groups() -> None:
    weights = range(1, 18)
    data = DataFrame({"x": 0, "w": weights, "g": [w % 2 for w in weights]})
    p = ggplot(data, aes("x", weight="w", group="g")) + stat_bindot(
        binpositions="all", binwidth=0.5, geom="point"
    )
    out = nw.from_native(p.layer_data())
    assert out.sort("group")["count"].to_list() == [72, 81]


def test_negative_integer_weight() -> None:
    from plotnine.exceptions import PlotnineError

    data = DataFrame({"x": [0.5, 0.6], "w": [-1, 1]})
    p = ggplot(data, aes("x", weight="w")) + stat_bindot(
        geom="point", binwidth=1
    )
    with pytest.raises(PlotnineError, match="nonnegative integers"):
        p.build()


def test_zero_weight_bins() -> None:
    from plotnine import after_stat

    data = DataFrame({"x": [0.5, 0.6], "w": [0, 0]})
    p = ggplot(data, aes("x", weight="w"))
    dropped = p + stat_bindot(geom="point", binwidth=1, drop=True)
    kept = p + stat_bindot(
        aes(y=after_stat("ncount")), geom="point", binwidth=1, drop=False
    )
    assert len(dropped.layer_data()) == 0
    out = nw.from_native(kept.layer_data())
    assert out.select("y", "density", "ndensity").rows() == [(0, 0, 0)]


def test_dotdensity_aesthetics() -> None:
    from plotnine import after_stat

    data = DataFrame({"x": [1, 1, 2]})
    p = ggplot(data, aes("x")) + stat_bindot(
        aes(y=after_stat("density")), geom="point", binwidth=0.5
    )
    out = nw.from_native(p.layer_data())
    assert out["y"].to_list() == pytest.approx([4 / 3, 2 / 3])
    assert out["ndensity"].to_list() == [1, 0.5]


def test_zero_weight_y_dots() -> None:
    data = DataFrame({"x": [1, 1], "y": [0.5, 1.5], "w": [0, 0]})
    p = ggplot(data, aes("x", "y", weight="w")) + geom_dotplot(
        binaxis="y", binwidth=1
    )
    assert not p.draw().axes[0].collections


@pytest.mark.parametrize("axis", ["x", "y"])
def test_unequal_dot_widths(axis: str) -> None:
    data = DataFrame({"v": [0.5, 1.5, 1.5]})
    mapping = aes("v") if axis == "x" else aes(1, "v")
    p = ggplot(data, mapping) + geom_dotplot(
        method="histodot", breaks=[0, 1, 3], binaxis=axis
    )
    (dots,) = p.draw().axes[0].collections
    a, b, c = [path.get_extents() for path in dots.get_paths()]
    if axis == "x":
        assert [a.xmin, a.xmax, b.xmin, b.xmax] == [0, 1, 1, 3]
        assert b.height == pytest.approx(2 * a.height)
        assert c.ymin == pytest.approx(b.ymax)
    else:
        assert [a.ymin, a.ymax, b.ymin, b.ymax] == [0, 1, 1, 3]
        assert b.width == pytest.approx(2 * a.width)
        assert c.xmin == pytest.approx(b.xmax)
        out = nw.from_native(p.layer_data())
        assert out["ymin"].min() == 0
        assert out["ymax"].max() == 3


@pytest.mark.parametrize("weight", [0, 2])
def test_histodot_empty_bins(weight: int) -> None:
    data = DataFrame({"x": [0.5], "w": [weight]})
    p = ggplot(data, aes("x", weight="w"))
    options = {"method": "histodot", "geom": "point", "breaks": [0, 1, 2]}
    dropped = p + stat_bindot(drop=True, **options)
    kept = p + stat_bindot(drop=False, **options)
    assert list(dropped.layer_data()["count"]) == ([weight] if weight else [])
    out = nw.from_native(kept.layer_data())
    assert out["count"].to_list() == [weight, 0]
    for column in ("density", "ncount", "ndensity"):
        assert out[column].to_list() == [int(weight > 0), 0]


def test_automatic_y_bins() -> None:
    from plotnine.exceptions import PlotnineWarning

    data = DataFrame({"x": [1] * 4, "y": [0, 1, 2, 100]})
    p = ggplot(data, aes("x", "y")) + stat_bindot(binaxis="y", geom="point")
    with pytest.warns(PlotnineWarning, match="bins=4"):
        out = p.layer_data()
    assert list(out["binwidth"]) == [25, 25]


def test_censored_y_dots() -> None:
    import warnings

    from plotnine import ylim
    from plotnine.exceptions import PlotnineWarning

    df = DataFrame({"x": [1, 1], "y": [100.2, 101.3]})
    p = ggplot(df, aes("x", "y")) + ylim(0, 1)
    with pytest.warns(PlotnineWarning, match="Removed 2 rows"):
        assert len((p + geom_dotplot(binaxis="y")).layer_data()) == 0
    with warnings.catch_warnings():
        warnings.simplefilter("error", PlotnineWarning)
        dots = geom_dotplot(binaxis="y", binwidth=1, na_rm=True)
        assert len((p + dots).layer_data()) == 0


def test_free_y_dot_limits() -> None:
    from plotnine import facet_wrap

    df = DataFrame({"x": [1, 1], "y": [0, 100], "f": ["a", "b"]})
    p = (
        ggplot(df, aes("x", "y"))
        + geom_dotplot(binaxis="y", binwidth=1)
        + facet_wrap("f", scales="free_y")
    )
    panels = p.build().layout.panel_params
    assert [panel.y.limits for panel in panels] == [(-0.5, 0.5), (99.5, 100.5)]
