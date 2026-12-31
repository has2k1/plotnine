import narwhals as nw
import pytest

from plotnine import aes, geom_point, ggplot, stat_hull

from .data import DataFrame, mtcars


def test_hull():
    p = (
        ggplot(mtcars)
        + aes("wt", "mpg", color="factor(cyl)")
        + geom_point()
        + stat_hull(size=1)
    )

    assert p == "hull"


def test_hull_area():
    # A 2x3 rectangle and a right-angled triangle, both with an
    # interior point
    data = DataFrame(
        {
            "x": [0, 2, 2, 0, 1, 0, 4, 0, 1],
            "y": [0, 0, 3, 3, 1, 0, 0, 5, 1],
            "g": list("aaaaabbbb"),
        }
    )
    p = ggplot(data, aes("x", "y", group="g")) + stat_hull()
    out = nw.from_native(p.layer_data())
    area = dict(out.select("group", "area").unique().iter_rows())

    assert area == pytest.approx({1: 6, 2: 10})
