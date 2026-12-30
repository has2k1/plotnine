import narwhals as nw
import numpy as np
import pytest
from matplotlib.colors import to_rgba

from plotnine import (
    aes,
    arrow,
    facet_grid,
    geom_freqpoly,
    geom_line,
    geom_path,
    geom_point,
    geom_step,
    ggplot,
    scale_color_identity,
    stat_ecdf,
    ylim,
)
from plotnine.exceptions import PlotnineWarning

from .data import DataFrame

# steps with diagonals at the ends
data = DataFrame(
    {
        "x": [1, 2, 3, 3, 4, 4, 5, 5, 6, 7],
        "y": [1, 2, 2, 3, 3, 4, 4, 5, 5, 6],
    }
)


def test_aesthetics():
    p = (
        ggplot(data, aes("x", "y"))
        + geom_path(size=4)
        + geom_path(aes(y="y+2", alpha="x"), size=4, show_legend=False)
        + geom_path(aes(y="y+4"), size=4, linetype="dashed", show_legend=False)
        + geom_path(aes(y="y+6", size="x"), color="red", show_legend=False)
        + geom_path(aes(y="y+8", color="x"), size=4)
    )

    assert p == "aesthetics"


def test_arrow():
    p = (
        ggplot(data, aes("x", "y"))
        + geom_path(size=2, arrow=arrow(ends="both", type="closed"))
        + geom_path(
            aes(y="y+2"),
            color="red",
            size=2,
            arrow=arrow(angle=60, length=0.8, ends="first"),
        )
        + geom_path(
            aes(y="y+4"), color="blue", size=2, arrow=arrow(length=0.8)
        )
    )

    assert p == "arrow"


def test_arrow_varying_color():
    data = DataFrame(
        {
            "x": [1, 2, 3, 4, 5, 6],
            "y": [1, 3, 2, 4, 2, 1],
            "group": [1, 1, 1, 1, 2, 2],
        }
    )
    p = ggplot(data, aes("x", "y", color="x", group="group")) + geom_path(
        arrow=arrow(ends="both")
    )

    lines, first, last = p.draw().axes[0].collections
    first_tips = [tuple(path.vertices[1]) for path in first.get_paths()]
    last_tips = [tuple(path.vertices[1]) for path in last.get_paths()]
    assert first_tips == [(1, 1), (5, 2)]
    assert last_tips == [(4, 4), (6, 1)]
    colors = lines.get_edgecolors()
    np.testing.assert_allclose(first.get_edgecolors(), colors[[0, 3]])
    np.testing.assert_allclose(last.get_edgecolors(), colors[[2, 3]])


def test_arrow_facets():
    data = DataFrame(
        {"x": [1, 3, 2, 4], "y": [10, 9, 10, 9], "z": ["a", "a", "b", "b"]}
    )

    p = (
        ggplot(data, aes("x", "y"))
        + geom_path(size=2, arrow=arrow(length=0.25))
        + facet_grid(cols="z")
    )
    assert p == "arrow_facets"


def test_step():
    p = (
        ggplot(data, aes("x"))
        + geom_step(aes(y="y"), size=4)
        + geom_step(aes(y="y+2"), color="red", direction="vh", size=4)
    )

    assert p == "step"


def test_step_mid():
    data = DataFrame({"x": range(9), "y": range(9)})
    p = (
        ggplot(data, aes("x", "y"))
        + geom_point(size=4)
        + geom_step(direction="mid", size=2)
    )

    assert p == "step_mid"


def test_line():
    # geom_path plots in given order. geom_line &
    # geom_step sort by x before plotting
    data2 = DataFrame({"x": data["x"].to_numpy()[::-1], "y": data["y"]})

    p = (
        ggplot(data2, aes("x"))
        + geom_path(aes(y="y"), size=4)
        + geom_line(aes(y="y+2"), color="blue", size=4)
        + geom_step(aes(y="y+4"), color="red", size=4)
    )

    assert p == "path_line_step"


data_missing = DataFrame(
    {
        "x": [1, 2, 3, 4, 5, 6, 7],
        "y1": [np.nan, 1, 2, 3, 4, np.nan, np.nan],
        "y2": [1.0, 2, 3, np.nan, np.nan, 6, 7],
    }
)


def test_missing_values():
    p = ggplot(data_missing, aes(x="x")) + geom_line(aes(y="y1"), size=2)

    with pytest.warns(PlotnineWarning):
        assert p == "missing_values"


def test_no_missing_values():
    p = ggplot(data_missing, aes(x="x")) + geom_line(aes(y="y2"), size=2)

    assert p == "no_missing_values"


def test_path_segments_with_singleton_group() -> None:
    data = DataFrame(
        {
            "A": [1, 2, 3, 4, 5],
            "B": [0, 2, 1, 0, 2],
            "C": [1, 2, 3, 4, 5],
            "D": ["red", "blue", "black", "green", "purple"],
        }
    )

    p = (
        ggplot(data, aes(x="A", y="C", group="B", color="D"))
        + geom_line(size=2)
        + scale_color_identity()
    )
    lines = p.draw().axes[0].collections[0]
    np.testing.assert_array_equal(
        lines.get_segments(), [[[1, 1], [4, 4]], [[2, 2], [5, 5]]]
    )
    np.testing.assert_allclose(
        lines.get_colors(), [to_rgba("red"), to_rgba("blue")]
    )


def test_empty_layer_data():
    # Stats that get no rows do not create their computed columns,
    # e.g. the y of stat_ecdf. The path should draw nothing.
    data = DataFrame({"x": np.array([], dtype=float)})
    p = ggplot(data, aes("x")) + stat_ecdf() + geom_freqpoly(bins=5)
    # Missing values are handled when the layers are drawn
    for lyr in p.build().layers:
        assert len(lyr.geom.handle_na(nw.from_native(lyr.data))) == 0


@pytest.mark.parametrize("n", [1, 5])
def test_fully_censored_path(n: int) -> None:
    data = DataFrame({"x": range(n), "y": 5})
    p = ggplot(data, aes("x", "y")) + geom_path() + ylim(0, 1)

    with pytest.warns(PlotnineWarning, match=f"Removed {n} rows"):
        p.draw_test()
