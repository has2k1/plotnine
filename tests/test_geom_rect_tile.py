import numpy as np
from matplotlib.offsetbox import AnchoredOffsetbox
from matplotlib.patches import Rectangle

from plotnine import (
    aes,
    coord_trans,
    geom_point,
    geom_rect,
    geom_tile,
    ggplot,
    labs,
)

from .data import DataFrame

n = 4

xmin = np.arange(1, n * 2, 2)
data = DataFrame(
    {
        "xmin": xmin,
        "x": xmin + 0.5,
        "y": 1.5,
        "xmax": range(2, n * 2 + 1, 2),
        "ymin": [1] * n,
        "ymax": [2] * n,
        "z": range(n),
    }
)


def test_rect_aesthetics():
    p = (
        ggplot(data, aes(xmin="xmin", xmax="xmax", ymin="ymin", ymax="ymax"))
        + geom_rect()
        + geom_rect(
            aes(ymin="ymin+2", ymax="ymax+2", alpha="z"), show_legend=False
        )
        + geom_rect(aes(ymin="ymin+4", ymax="ymax+4", fill="factor(z)"))
        + geom_rect(
            aes(ymin="ymin+6", ymax="ymax+6", color="factor(z+1)"), size=2
        )
        + geom_rect(
            aes(ymin="ymin+8", ymax="ymax+8", linetype="factor(z+2)"),
            color="yellow",
            size=2,
        )
        +
        # for comparison with geom_tile which
        # has labels by default
        labs(x="x", y="y")
    )

    assert p == "rect-aesthetics"


def test_rect_nofill():
    p = (
        ggplot(data)
        + aes(xmin="xmin", xmax="xmax", ymin="ymin", ymax="ymax")
        + geom_rect(color="red", fill=None, size=2)
        + geom_rect(
            aes(ymin="ymin+2", ymax="ymax+2"),
            color="blue",
            fill="none",
            size=2,
        )
        + geom_rect(
            aes(ymin="ymin+4", ymax="ymax+4"), color="green", fill="", size=2
        )
        + geom_rect(
            aes(ymin="ymin+6", ymax="ymax+6"),
            color="yellow",
            fill="gray",
            size=2,
        )
    )

    assert p == "rect-nofill"


def test_tile_aesthetics():
    p = (
        ggplot(data, aes("x", "y", width=1, height=1))
        + geom_tile()
        + geom_tile(aes(y="y+2", alpha="z"), show_legend=False)
        + geom_tile(aes(y="y+4", fill="factor(z)"))
        + geom_tile(aes(y="y+6", color="factor(z+1)"), size=2)
        + geom_tile(
            aes(y="y+8", linetype="factor(z+2)"), color="yellow", size=2
        )
    )

    assert p == "tile-aesthetics"


def test_tile_hatch() -> None:
    df = DataFrame({"x": [1, 2], "y": [1, 1], "g": ["a", "b"]})
    p = (
        ggplot(df, aes("x", "y"))
        + geom_tile(hatch="//")
        + geom_tile(aes(y="y+1", hatch="g"))
    )
    fig = p.draw()

    assert "//" in {c.get_hatch() for c in fig.axes[0].collections}
    (guide,) = fig.findobj(AnchoredOffsetbox)
    patterns = {r.get_hatch() for r in guide.findobj(Rectangle)}
    assert len(patterns - {None, ""}) == 2


def test_infinite_rects():
    data = DataFrame({"x": range(10), "y": range(10)})
    rdata = DataFrame(
        {
            "xmin": [3],
            "xmax": 7,
            "ymin": -np.inf,
            "ymax": np.inf,
        }
    )

    p = (
        ggplot(data, aes("x", "y"))
        + geom_point()
        + geom_rect(
            data=rdata,
            mapping=aes(xmin="xmin", xmax="xmax", ymin="ymin", ymax="ymax"),
            alpha=0.2,
            inherit_aes=False,
        )
    )

    assert p == "infinite-rects"


def test_coord_trans():
    data = DataFrame({"x": range(10), "y": range(10)})
    rdata = DataFrame(
        {
            "xmin": [3],
            "xmax": 7,
            "ymin": -np.inf,
            "ymax": np.inf,
        }
    )

    p = (
        ggplot(data, aes("x", "y"))
        + geom_point()
        + geom_rect(
            data=rdata,
            mapping=aes(xmin="xmin", xmax="xmax", ymin="ymin", ymax="ymax"),
            alpha=0.2,
            inherit_aes=False,
        )
        + coord_trans()
    )

    assert p == "coord-trans"


def test_coord_trans_groups():
    data = DataFrame(
        {
            "xmin": [0, 2, 4],
            "xmax": [1, 3, 5],
            "ymin": [0, 2, 4],
            "ymax": [1, 3, 5],
            "c": list("abc"),
        }
    )

    p = (
        ggplot(data)
        + geom_rect(
            aes(xmin="xmin", xmax="xmax", ymin="ymin", ymax="ymax", fill="c")
        )
        + coord_trans()
    )
    assert p == "coord-trans-groups"
