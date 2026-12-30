import matplotlib as mpl
import numpy as np

from plotnine import aes, coord_radial, geom_col, geom_polygon, ggplot

from .data import DataFrame

data = DataFrame(
    {
        "x": ([1, 2, 3, 2] + [5, 6, 7] + [9, 9, 10, 11, 11, 10]),
        "y": ([2.0, 3, 2, 1] + [1, 3, 1] + [1.5, 2.5, 3, 2.5, 1.5, 1]),
        "z": ([1] * 4 + [2] * 3 + [3] * 6),
    }
)


def test_aesthetics():
    p = (
        ggplot(data, aes("x", group="factor(z)"))
        + geom_polygon(aes(y="y"))
        + geom_polygon(aes(y="y+3", alpha="z"))
        + geom_polygon(
            aes(y="y+6", linetype="factor(z)"),
            color="brown",
            fill=None,
            size=2,
        )
        + geom_polygon(aes(y="y+9", color="z"), fill=None, size=2)
        + geom_polygon(aes(y="y+12", fill="factor(z)"))
        + geom_polygon(
            aes(y="y+15", size="z"), color="yellow", show_legend=False
        )
    )

    assert p == "aesthetics"


def test_no_fill():
    p = (
        ggplot(data, aes("x", group="factor(z)"))
        + geom_polygon(aes(y="y"), fill=None, color="red", size=2)
        + geom_polygon(aes(y="y+2"), fill="none", color="green", size=2)
        + geom_polygon(aes(y="y+4"), fill="none", color="blue", size=2)
    )
    assert p == "no_fill"


def test_empty_outline_colour() -> None:
    df = DataFrame({"x": [1, 2, 3], "y": [1, 2, 1], "g": ["a"] * 3})
    p = ggplot(df, aes("x", "y", fill="g"))
    polygon = p + geom_polygon(color="")
    bars = p + geom_col(color="") + coord_radial()
    for plot in (polygon, bars):
        for collection in plot.draw().axes[0].collections:
            edges = np.asarray(collection.get_edgecolor())
            assert not edges[:, 3].any()


def holed_and_solid(solid_subgroup: float = 0) -> DataFrame:
    """
    Create a holed square beside a solid square

    `solid_subgroup` identifies the solid square's only ring. A missing
    value represents the same ring as an explicit number.
    """
    # Opposite winding makes the inner ring a hole.
    return DataFrame(
        {
            "x": [0, 4, 4, 0] + [1, 1, 3, 3] + [5, 9, 9, 5],
            "y": [0, 0, 4, 4] + [1, 3, 3, 1] + [0, 0, 4, 4],
            "sub": np.repeat([0, 1, solid_subgroup], 4),
            "g": ["holed"] * 8 + ["solid"] * 4,
        }
    )


def test_numbered_subgroups_draw_polygon_holes():
    # An explicit number and a missing value both identify the solid
    # polygon's only ring, so both inputs must render identically.
    numbered, missing = (
        ggplot(holed_and_solid(sub), aes("x", "y", group="g", subgroup="sub"))
        + geom_polygon(fill="steelblue", color="black", size=1)
        for sub in (0, np.nan)
    )
    assert numbered == "holes"
    assert missing == "holes"


def test_numbered_subgroups_preserve_polar_polygon_holes():
    # Non-linear coordinates interpolate every edge. Preserve ring
    # boundaries while treating consecutive missing subgroup values as
    # one continuous ring.
    numbered, missing = (
        ggplot(holed_and_solid(sub), aes("x", "y", group="g", subgroup="sub"))
        + geom_polygon(fill="steelblue", color="black", size=1)
        + coord_radial()
        for sub in (0, np.nan)
    )
    assert numbered == "holes_polar"
    assert missing == "holes_polar"


def test_polygon_literal_hatch() -> None:
    p = ggplot(
        holed_and_solid(), aes("x", "y", group="g", subgroup="sub")
    ) + geom_polygon(hatch="//")
    with mpl.rc_context({"hatch.linewidth": 0.75}):
        fig = p.draw()
    hatches = [c for c in fig.axes[0].collections if c.get_hatch()]
    assert [c.get_hatch() for c in hatches] == ["//", "//"]
    assert all(c.get_hatch_linewidth() == 0.75 for c in hatches)


def test_polygon_hatch_linewidth() -> None:
    from matplotlib.patches import Rectangle

    p = ggplot(data, aes("x", "y", hatch="factor(z)")) + geom_polygon(
        hatch_linewidth=2.5
    )
    fig = p.draw()
    polygons = [c for c in fig.axes[0].collections if c.get_hatch()]
    keys = [r for r in fig.findobj(Rectangle) if r.get_hatch()]
    assert len(polygons) == len(keys) == 3
    assert all(a.get_hatch_linewidth() == 2.5 for a in [*polygons, *keys])
