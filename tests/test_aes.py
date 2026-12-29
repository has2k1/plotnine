import narwhals as nw
import numpy as np
import pytest

from plotnine import (
    aes,
    after_stat,
    geom_bar,
    geom_col,
    geom_crossbar,
    geom_point,
    ggplot,
    labs,
    scale_x_log10,
    scale_y_log10,
    stage,
    stat_bin_2d,
    stat_ecdf,
    stat_function,
)
from plotnine.mapping._atomic import broadcast_ae_value

from .data import DataFrame, categorical

data = DataFrame(
    {
        "x": categorical(["b", "d", "c", "a"], ordered=True),
        "y": [1, 2, 3, 4],
    }
)


def test_reorder():
    p = (
        ggplot(data, aes("reorder(x, y)", "y", fill="reorder(x, y)"))
        + geom_col()
    )
    assert p == "reorder"


@pytest.mark.pandas_only
def test_reorder_index():
    # The dataframe is created with ordering according to the y
    # variable. So the x index should be ordered acc. to y too
    p = ggplot(data, aes("reorder(x, x.index)", "y")) + geom_col()
    assert p == "reorder_index"


def test_reorder_row_order():
    # Like test_reorder_index, but without the index (which only
    # pandas has)
    p = ggplot(data, aes("reorder(x, np.arange(len(x)))", "y")) + geom_col()
    assert p == "reorder_row_order"


def test_labels_series():
    p = ggplot(data, aes(x=data["x"], y=data["y"])) + geom_col() + labs(y="yy")
    p.draw()
    assert p.labels.x == "x"
    assert p.labels.y == "yy"


def test_labels_lists():
    p = ggplot(data, aes(x=[0, 1, 2, 3], y=range(4))) + geom_col()
    p.draw()
    assert p.labels.x is None
    assert p.labels.y is None


def test_narwhals_labels() -> None:
    x = nw.col("x")
    labels = aes(
        x.mean(), nw.col("x).mean("), color=x.name.suffix("_2")
    ).labels
    assert labels.x == "x"
    assert labels.y == "x).mean("
    assert labels.color == "x_2"
    assert aes(nw.col("speed (km/h)")).labels.x == "speed (km/h)"
    assert aes(x.name.prefix("pre_")).labels.x == "pre_x"
    assert aes(x.alias("d").name.keep()).labels.x == "x"
    assert aes(x.alias("d").name.suffix("_2")).labels.x is None


def test_narwhals_arithmetic_labels() -> None:
    x, y, z = nw.col("x"), nw.col("y"), nw.col("z")
    assert aes(x + y).labels.x == "x + y"
    assert aes(x - y).labels.x == "x - y"
    assert aes((x - y) * z).labels.x == "(x - y) * z"
    assert aes(2 - (x - y)).labels.x == "2 - (x - y)"
    assert aes(x - 2 / y).labels.x == "x - 2 / y"
    assert aes(x / (y * z)).labels.x == "x / (y * z)"
    assert aes(x // 2 % y).labels.x == "x // 2 % y"
    assert aes((x**2) ** y).labels.x == "(x ** 2) ** y"
    assert aes((-x) ** y).labels.x == "(-x) ** y"
    assert aes((x - 2).alias("literal")).labels.x == "literal"
    assert aes(2 * x).labels.x == "2 * x"
    assert aes(x * 2).labels.x == "x * 2"
    assert aes(2 * (x + y)).labels.x == "2 * (x + y)"
    assert aes((x + y) * z).labels.x == "(x + y) * z"
    assert aes(x + 2 * y).labels.x == "x + 2 * y"
    assert aes(x + (y + z)).labels.x == "x + (y + z)"
    assert aes((x + y).name.suffix("_sum")).labels.x == "x_sum"
    assert aes(x.alias("distance") * 2).labels.x == "distance * 2"
    assert aes((2 * x).alias("total")).labels.x == "total"
    assert aes(x + nw.nth(0)).labels.x is None


def test_narwhals_bitwise_labels() -> None:
    x, y, z = nw.col("x"), nw.col("y"), nw.col("z")
    assert aes(~x).labels.x == "~x"
    assert aes(~(x | y)).labels.x == "~(x | y)"
    assert aes(x | ~y & z).labels.x == "x | ~y & z"
    assert aes((x | y) & z).labels.x == "(x | y) & z"
    assert aes(True & x).labels.x == "True & x"
    if hasattr(x, "__xor__"):
        assert aes(x ^ (y | z)).labels.x == "x ^ (y | z)"


def test_narwhals_unknown_names() -> None:
    def rename(name: str) -> str:
        pytest.fail("Label lookup called the user's naming function")

    expr = nw.col("x").name.map(rename)
    assert aes(expr).labels.x is None
    assert aes(expr.alias("known")).labels.x == "known"
    assert aes(nw.nth(0)).labels.x is None
    assert aes(nw.col("x", "y")).labels.x is None


def test_narwhals_axis_titles() -> None:
    df = DataFrame({"speed (km/h)": [1, 2], "x": [3, 4]})
    p = (
        ggplot(df, aes(x=nw.col("speed (km/h)")))
        + geom_point(aes(y=nw.col("x").alias("distance") * 2))
        + geom_point(aes(y="x"))
    )
    p.draw_test()
    targets = p.theme.targets
    assert targets.axis_title_x_bottom is not None
    assert targets.axis_title_x_bottom.get_text() == "speed (km/h)"
    assert targets.axis_title_y_left is not None
    assert targets.axis_title_y_left.get_text() == "distance * 2"
    assert p.labels.x == "speed (km/h)"
    assert p.labels.y is None

    q = p + labs(x="", y="Distance travelled")
    q.draw_test()
    assert q.theme.targets.axis_title_x_bottom is None
    assert q.theme.targets.axis_title_y_left is not None
    assert q.theme.targets.axis_title_y_left.get_text() == "Distance travelled"


def test_narwhals_stage_labels() -> None:
    x = nw.col("x")
    assert aes(stage(start=x, after_scale="x")).labels.x == "x"
    assert aes(stage(after_scale=2 * x)).labels.x == "2 * x"
    assert aes(stage(start=x, after_stat=x + 1)).labels.x == "x + 1"
    assert aes(after_stat("I(count)")).labels.x == "I(count)"

    count = nw.col("count").alias("Observations")
    p = (
        ggplot(data, aes("x", after_stat(count)))
        + geom_bar(data=data[:0])
        + geom_bar()
    )
    p.draw_test()
    assert p.labels.y == "Observations"


def test_irregular_shapes():
    import matplotlib.path as mpath

    five_point_astericks = (5, 2, 60)
    house = ((-2, -4), (-2, -1), (0, 1), (2, -1), (2, -4), (-2, -4))

    star = mpath.Path.unit_regular_star(6)
    circle = mpath.Path.unit_circle()

    cut_star = mpath.Path(
        vertices=[*circle.vertices, *star.vertices[::-1]],  # pyright: ignore[reportGeneralTypeIssues,reportIndexIssue,reportArgumentType]
        codes=[*circle.codes, *star.codes],  # pyright: ignore[reportOptionalIterable,reportGeneralTypeIssues]
    )

    p = (
        ggplot(data, aes("x", "y"))
        + geom_point(shape=five_point_astericks, size=10)
        + geom_point(aes(y="y-.5"), shape=house, size=10)
        + geom_point(aes(y="y-1"), shape=cut_star, size=10)
    )

    assert p == "irregular_shapes"


class TestTransScale:
    df1 = DataFrame({"var": np.arange(1, 11) / 10})

    def test_stat_function(self):
        p = (
            ggplot(self.df1, aes(x="var"))
            + geom_point(aes(y="var"))
            + stat_function(fun=lambda x: x)
            + scale_y_log10()
        )
        assert p == "test_stat_function"

    def test_stat_ecdf(self):
        p = (
            ggplot(self.df1, aes(x="var"))
            + geom_point(aes(y="var"))
            + stat_ecdf()
            + scale_y_log10()
        )

        with pytest.warns(RuntimeWarning):
            assert p == "stat_ecdf"

    def test_stat_bin_2d(self):
        data = DataFrame({"x": [1, 10, 100, 1000], "y": range(4)})
        p = ggplot(data, aes("x", "y")) + stat_bin_2d(bins=3) + scale_x_log10()
        assert p == "stat_bin_2d"

    def test_geom_crossbar(self):
        data = DataFrame({"x": "x", "y": np.linspace(0.1, 1, 10)})

        p = (
            ggplot(data, aes("x", "y"))
            + geom_crossbar(
                aes(
                    ymin=after_stat("lower"),
                    y=stage(start="y", after_stat="middle"),
                    ymax=after_stat("upper"),
                ),
                stat="boxplot",
            )
            + scale_y_log10()
        )
        assert p == "geom_crossbar"


def test_sequence_labels() -> None:
    assert aes(color=["Treatment"]).labels.color == "Treatment"
    assert aes(color=["Treatment", "Control"]).labels.color is None


def test_broadcast_ae_value() -> None:
    assert broadcast_ae_value("red", "color", 3) == ["red"] * 3
    for ae, value in (
        ("color", (1, 0, 0)),
        ("color", (1, 0, 0, 0.5)),
        ("linetype", (0, (3, 2))),
        ("shape", (4, 1, 45)),
    ):
        assert broadcast_ae_value(value, ae, 2) == [value, value]

    for invalid in ("tada", (0, (3, 2.0)), (0, (3, 2, 1))):
        with pytest.raises(ValueError):
            broadcast_ae_value(invalid, "linetype", 2)

    with pytest.raises(ValueError):
        broadcast_ae_value("red", "not_an_aesthetic", 3)
