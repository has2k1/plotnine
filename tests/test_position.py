import string
from typing import Literal

import numpy as np
import pytest

from plotnine import (
    aes,
    after_stat,
    facet_wrap,
    geom_bar,
    geom_boxplot,
    geom_col,
    geom_jitter,
    geom_point,
    geom_rect,
    geom_segment,
    geom_text,
    ggplot,
    position_dodge,
    position_dodge2,
    position_jitter,
    position_jitterdodge,
    position_nudge,
    position_stack,
    scale_y_log10,
    stage,
    xlim,
)
from plotnine.exceptions import PlotnineError, PlotnineWarning
from plotnine.layer import layer

from .data import DataFrame

n = 6
m = 10
random_state = np.random.RandomState(1234567890)
data1 = DataFrame({"x": [1, 2, 1, 2], "y": [1, 1, 2, 2]})
data2 = DataFrame(
    {
        "x": np.repeat(range(n + 1), range(n + 1)),
        "z": np.repeat(range(n // 2), range(3, n * 2, 4)),
    }
)
data3 = DataFrame(
    {
        "x": random_state.choice(["A", "B"], n * m),
        "y": random_state.randint(0, 20, n * m),
        "c": random_state.choice([False, False, True, False], n * m),
    }
)
random_state.seed(1234567890)


def test_jitter():
    data1 = DataFrame({"x": [1, 2, 1, 2], "y": [1, 1, 2, 2]})
    p = (
        ggplot(data1, aes("x", "y"))
        + geom_point(size=10)
        + geom_jitter(size=10, color="red", random_state=random_state)
        + geom_jitter(
            size=10,
            color="blue",
            width=0.1,
            height=0.1,
            random_state=random_state,
        )
    )
    assert p == "jitter"

    with pytest.raises(PlotnineError):
        geom_jitter(position=position_jitter(), width=0.1)


def test_nudge():
    p = (
        ggplot(data1, aes("x", "y"))
        + geom_point(size=10)
        + geom_point(size=10, color="red", position=position_nudge(0.25, 0.25))
    )
    assert p == "nudge"


def test_stack():
    p = ggplot(data2, aes("factor(z)")) + geom_bar(
        aes(fill="factor(x)"), position="stack"
    )
    assert p == "stack"


def test_stack_negative():
    data = DataFrame({"x": [1, 2, 1, 2], "y": [-1, 1, 2, -2]})
    p = (
        ggplot(data)
        + geom_col(aes("factor(x)", "y", fill="factor(y)"), position="stack")
        + geom_text(
            aes("factor(x)", "y", label="y"),
            position=position_stack(vjust=0.5),
        )
    )

    assert p == "stack-negative"


def test_stack_non_linear_scale():
    data = DataFrame(
        {
            "x": "x",
            "value": [0.1, 10, 100, 1000],
            "cat": ["small", "small", "big", "big"],
        }
    )

    p = (
        ggplot(data, aes("x", "value", fill="cat"))
        + geom_col()
        + scale_y_log10()
    )

    with pytest.warns(RuntimeWarning) as rec:
        assert p == "stack-non-linear-scale"
        assert len(rec) == 1


def test_fill():
    p = ggplot(data2, aes("factor(z)")) + geom_bar(
        aes(fill="factor(x)"), position="fill"
    )
    assert p == "fill"


def test_dodge():
    p = ggplot(data2, aes("factor(z)")) + geom_bar(
        aes(fill="factor(x)"), position="dodge"
    )
    assert p == "dodge"


def test_dodge_preserve_single():
    data1 = DataFrame({"x": ["a", "b", "b"], "y": ["a", "a", "b"]})
    p = ggplot(data1, aes("x", fill="y")) + geom_bar(
        position=position_dodge(preserve="single")
    )
    assert p == "dodge_preserve_single"


def test_dodge_preserve_single_text():
    data1 = DataFrame({"x": ["a", "b", "b", "b"], "y": ["a", "a", "b", "b"]})

    d = position_dodge(preserve="single", width=0.9)
    p = (
        ggplot(data1, aes("x", fill="y"))
        + geom_bar(position=d)
        + geom_text(
            aes(y=after_stat("count"), label=after_stat("count")),
            stat="count",
            position=d,
            va="bottom",
        )
    )
    assert p == "dodge_preserve_single_text"


def test_dodge_segment():
    data = DataFrame(
        {
            "x": list("aaaabbbb"),
            "y": [1, 2, 4, 5, 6, 7, 9, 10],
            "g": list("rrssrrss"),
        }
    )
    p = (
        ggplot(data, aes("x", "y"))
        + geom_segment(
            aes(
                x=stage("x", after_stat="x-.45"),
                xend=after_stat("x+.45"),
                yend=after_stat("y"),
            ),
            stat="summary",
            fun_y=np.mean,
        )
        + geom_segment(
            aes(
                x=stage("x", after_stat="x-.45"),
                xend=after_stat("x+.45"),
                yend=after_stat("y"),
                color="g",
            ),
            stat="summary",
            position=position_dodge(width=0.9),
            fun_y=np.mean,
        )
        + geom_point(aes(y="y", color="g"), position=position_dodge(width=0.9))
    )

    assert p == "dodge_segment"


def test_dodge2():
    p = ggplot(data3, aes("x", "y", color="c")) + geom_boxplot(
        position="dodge2", size=2
    )
    assert p == "dodge2"


def test_dodge2_varwidth():
    p = ggplot(data3, aes("x", "y", color="c")) + geom_boxplot(
        position=position_dodge2(preserve="single"), varwidth=True, size=2
    )
    assert p == "dodge2_varwidth"


@pytest.mark.parametrize(
    "left, centres, width",
    [
        ([0, 2, 4], [0.5, 2.5, 4.5], 1),
        ([0, 0, 0], [1 / 6, 1 / 2, 5 / 6], 1 / 3),
    ],
)
def test_dodge2_preserve_single_interval(
    left: list[int], centres: list[float], width: float
) -> None:
    # The lone rectangle in the second panel shares the first panel's width.
    data = DataFrame({"left": [*left, 0], "panel": [1, 1, 1, 2]})
    p = (
        ggplot(data, aes(xmin="left", xmax="left + 1", ymin=0, ymax=1))
        + geom_rect(position=position_dodge2(preserve="single", padding=0))
        + facet_wrap("panel")
    )

    out = p.layer_data()
    np.testing.assert_allclose(out["x"], [*centres, 0.5])
    np.testing.assert_allclose(out["xmax"] - out["xmin"], width)


@pytest.mark.parametrize(
    ("preserve", "expected"),
    [
        ("total", [[0.5, 1.5], [1.5, 2.5]]),
        ("single", [[-0.5, 1.5], [1.5, 3.5]]),
    ],
)
def test_dodge2_integer_bounds(preserve, expected):
    data = pd.DataFrame({"xmin": [0, 1], "xmax": [2, 3], "group": ["a", "b"]})
    mapping = aes(xmin="xmin", xmax="xmax", ymin=0, ymax=1, group="group")
    position = position_dodge2(preserve=preserve, padding=0)
    plot = ggplot(data, mapping) + geom_rect(position=position)

    bounds = plot.build().layers[0].data[["xmin", "xmax"]]

    np.testing.assert_allclose(bounds, expected)


def test_jitterdodge():
    data = DataFrame(
        {
            "x": np.ones(n * 2),
            "y": np.repeat(np.arange(n), 2),
            "letters": np.repeat(list(string.ascii_lowercase[:n]), 2),
        }
    )
    position = position_jitterdodge(random_state=random_state)

    p = (
        ggplot(data, aes("x", "y", fill="letters"))
        + geom_point(size=10, fill="black")
        + geom_point(size=10, position=position)
    )
    assert p == "jitterdodge"


def test_position_from_geom():
    lyr = layer(geom=geom_point(position="jitter"))
    assert isinstance(lyr.position, position_jitter)

    lyr = layer(geom=geom_point(position="position_jitter"))
    assert isinstance(lyr.position, position_jitter)

    lyr = layer(geom=geom_point(position=position_jitter()))
    assert isinstance(lyr.position, position_jitter)

    lyr = layer(geom=geom_point(position=position_jitter))
    assert isinstance(lyr.position, position_jitter)


def test_dodge_empty_data():
    empty_data = DataFrame({"x": [], "y": []})
    p = (
        ggplot(data1, aes("x", "y"))
        + geom_point()
        + geom_rect(
            empty_data,
            aes(xmin="x", xmax="x+1", ymin="y", ymax="y+1"),
            position="dodge",
        )
    )
    p.draw_test()


@pytest.mark.parametrize("order", [[0, 1, 2, 3], [0, 2, 1, 3]])
@pytest.mark.parametrize("as_array", [False, True])
def test_dodge_width_per_row(order: list[int], as_array: bool) -> None:
    data = DataFrame(
        {
            "x": 1,
            "g": np.array([1, 2, 1, 2])[order],
            "f": np.array(["a", "a", "b", "b"])[order],
        }
    )
    width = np.array([0.8, 0.4, 0.6, 0.6])[order]
    if not as_array:
        width = width.tolist()
    p = (
        ggplot(data, aes("x", "g", group="g"))
        + geom_point(position=position_dodge(width=width))
        + facet_wrap("f")
    )
    out = p.layer_data()
    np.testing.assert_allclose(out["x"], [1.1, 0.8, 1.15, 0.85])
    np.testing.assert_allclose(out["xmax"] - out["xmin"], [0.4, 0.4, 0.3, 0.3])


@pytest.mark.parametrize("preserve", ["single", "total"])
def test_dodge2_censored_intervals(
    preserve: Literal["single", "total"],
) -> None:
    data = DataFrame({"left": [0, 3, 3], "panel": [1, 1, 2]})
    p = (
        ggplot(data, aes(xmin="left", xmax="left + 1", ymin=0, ymax=1))
        + geom_rect(position=position_dodge2(preserve=preserve))
        + facet_wrap("panel")
        + xlim(-1, 2)
    )
    with pytest.warns(PlotnineWarning, match="geom_rect : Removed 2 rows"):
        fig = p.draw()
    paths = fig.axes[0].collections[0].get_paths()
    assert len(paths) == 1
    np.testing.assert_array_equal(paths[0].get_extents().intervalx, [0, 1])
    assert not fig.axes[1].collections


def test_dodge2_nested_intervals() -> None:
    # Three intervals lie inside [0, 10]. [10, 14] only touches it.
    data = DataFrame({"left": [7, 0, 5, 10, 1], "right": [9, 10, 7, 14, 3]})
    p = ggplot(
        data, aes(xmin="left", xmax="right", ymin=0, ymax="right")
    ) + geom_rect(position=position_dodge2(padding=0))

    out = p.layer_data()
    np.testing.assert_array_equal(out["ymax"], [3, 10, 7, 9, 14])
    np.testing.assert_allclose(out["xmin"], [3, 3.5, 6, 6.5, 10])
    np.testing.assert_allclose(out["xmax"], [3.5, 6, 6.5, 7, 14])


def test_dodge2_censored_points() -> None:
    data = DataFrame({"x": [1, 3, 3], "y": 1, "panel": [1, 1, 2]})
    p = (
        ggplot(data, aes("x", "y"))
        + geom_point(position=position_dodge2(width=0.8))
        + facet_wrap("panel")
        + xlim(0, 2)
    )
    with pytest.warns(PlotnineWarning, match="geom_point : Removed 2 rows"):
        fig = p.draw()
    points = fig.axes[0].collections[0].get_offsets()
    np.testing.assert_allclose(np.asarray(points), [[1, 1]])
    assert not fig.axes[1].collections


def test_dodge2_preserves_overlapping_bar_widths() -> None:
    df = DataFrame({"x": [1.0, 1.5], "g": ["a", "b"]})
    p = ggplot(df, aes(group="g"))
    dodge = position_dodge2(preserve="single", padding=0)
    bars = p + geom_col(aes("x", y=1), width=1, position=dodge)
    rects = p + geom_rect(
        aes(xmin="x - 0.5", xmax="x + 0.5", ymin=0, ymax=1), position=dodge
    )
    for plot in (bars, rects):
        out = plot.layer_data()
        np.testing.assert_allclose(out["x"], [1, 1.5])
        np.testing.assert_allclose(out["xmax"] - out["xmin"], 0.5)
