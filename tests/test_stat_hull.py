import pandas as pd
import pytest

from plotnine import aes, geom_point, ggplot, stat_hull
from plotnine.data import mtcars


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
    data = pd.DataFrame(
        {
            "x": [0, 2, 2, 0, 1, 0, 4, 0, 1],
            "y": [0, 0, 3, 3, 1, 0, 0, 5, 1],
            "g": list("aaaaabbbb"),
        }
    )
    p = ggplot(data, aes("x", "y", group="g")) + stat_hull()
    area = p.layer_data().groupby("group")["area"].unique()

    assert area.loc[1] == pytest.approx([6])
    assert area.loc[2] == pytest.approx([10])
