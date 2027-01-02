import re
from io import BytesIO, StringIO
from xml.etree import ElementTree

import matplotlib as mpl
import narwhals as nw
import numpy as np
import pytest
from matplotlib.backends.backend_agg import FigureCanvasAgg

from plotnine import (
    aes,
    after_stat,
    coord_polar,
    geom_bar,
    geom_col,
    geom_histogram,
    geom_text,
    ggplot,
    scale_color_manual,
    scale_hatch_identity,
    scale_hatch_manual,
    scale_x_sqrt,
    theme_void,
)
from plotnine.exceptions import PlotnineError
from plotnine.stats.binning import freedman_diaconis_bins

from .data import DataFrame

n = 10  # Some even number greater than 2

# ladder: 0 1 times, 1 2 times, 2 3 times, ...
data = DataFrame(
    {
        "x": np.repeat(range(n + 1), range(n + 1)),
        "z": np.repeat(range(n // 2), range(3, n * 2, 4)),
    }
)


def test_bar_count():
    p = ggplot(data, aes("x")) + geom_bar(aes(fill="factor(z)"))

    assert p == "bar-count"


def test_col():
    # The color indicates reveals the edges and the stacking
    # that is going on.
    p = ggplot(data) + geom_col(aes("x", "z", fill="factor(z)"), color="black")

    assert p == "col"


def test_col_hatch() -> None:
    df = DataFrame(
        {"x": ["a", "b", "c"], "y": [3, 5, 2], "g": ["u", "v", "w"]}
    )
    p = ggplot(df, aes("x", "y", fill="g", hatch="g")) + geom_col(
        color="black"
    )

    assert p == "col_hatch"


def test_col_hatch_overlap() -> None:
    df = DataFrame({"x": [1, 1], "y": [4, 2], "h": ["////", ""]})
    p = (
        ggplot(df, aes("x", "y", hatch="h"))
        + geom_col(position="identity", fill="white", color="black")
        + scale_hatch_identity(guide=None)
    )
    fig = p.draw()
    canvas = FigureCanvasAgg(fig)
    canvas.draw()
    pixels = np.asarray(canvas.buffer_rgba())[::-1, :, :3]

    # Sample inside each bar, away from the outlines.
    (x1, y1), (x2, y2), (_, y3), (_, y4) = (
        fig.axes[0]
        .transData.transform([(0.8, 0.5), (1.2, 1.5), (0.8, 2.5), (1.2, 3.5)])
        .astype(int)
    )
    assert np.all(pixels[y1:y2, x1:x2] == 255)
    assert np.any(pixels[y3:y4, x1:x2] < 128)


@pytest.mark.parametrize(
    ("outline", "opacity"),
    [
        ("#abc", 0.2),
        ("#abc6", 0.4),
        ("#abcf", 1),
        ("#abc0", 0),
        ("#aabbcc00", 0),
        ("0.5", 0.2),
        ("C0", 0.2),
        (None, 0.2),
        (np.nan, 0.2),
    ],
)
def test_col_hatch_colour(outline: str | float | None, opacity: float) -> None:
    from matplotlib.collections import PolyCollection
    from matplotlib.colors import to_rgba
    from matplotlib.patches import Rectangle

    from plotnine._mpl import MPL_LT_311

    df = DataFrame({"x": [1], "y": [1], "g": ["a"]})
    p = ggplot(df, aes("x", "y", hatch="g")) + geom_col(
        color=outline, alpha=0.2
    )
    with mpl.rc_context({"patch.edgecolor": "red", "hatch.color": "lime"}):
        fig = p.draw()
    patterns = [
        a
        for a in fig.findobj()
        if isinstance(a, (Rectangle, PolyCollection)) and a.get_hatch()
    ]
    if not opacity:
        assert not patterns
        return

    expected = to_rgba(
        outline if isinstance(outline, str) else "black", opacity
    )
    assert len(patterns) == 2
    for artist in patterns:
        colour = (
            artist.get_edgecolor() if MPL_LT_311 else artist.get_hatchcolor()
        )
        np.testing.assert_allclose(np.ravel(colour), expected)


@pytest.mark.parametrize("polar", [False, True])
def test_col_hatch_strokes(polar: bool) -> None:
    df = DataFrame({"x": [1, 2], "y": [2, 3], "g": ["a", "b"]})
    p = (
        ggplot(df, aes("x", "y", hatch="g"))
        + scale_hatch_manual(values=["//", "*"])
        + theme_void()
    )
    if polar:
        p += coord_polar()

    visible = (
        p
        + geom_col(
            aes(color="g"), fill="white", alpha=0.2, hatch_linewidth=1.5
        )
        + scale_color_manual(values=["red", "blue"])
    )
    hidden = p + geom_col(color="none")

    def export(plot: ggplot) -> ElementTree.Element:
        svg = StringIO()
        with mpl.rc_context({"hatch.color": "lime"}):
            plot.draw().savefig(svg, format="svg")
        return ElementTree.fromstring(svg.getvalue())

    assert not export(hidden).findall(".//{*}pattern")
    svg = export(visible)
    patterns = [
        path.attrib["style"] for path in svg.findall(".//{*}pattern/{*}path")
    ]
    # Each colour appears in the panel and in its denser legend key.
    for colour in ("#ff0000", "#0000ff"):
        assert sum(f"stroke: {colour}" in style for style in patterns) == 2
    assert all("stroke-width: 1.5" in style.split("; ") for style in patterns)

    # Apply opacity once to the entire pattern, including star interiors.
    assert all("opacity" not in style for style in patterns)
    styles = (path.get("style", "") for path in svg.iter())
    overlays = [style for style in styles if "fill: url(" in style]
    assert len(overlays) == 4
    assert all("opacity: 0.2" in style.split("; ") for style in overlays)


def test_col_hatch_pdf_opacity() -> None:
    df = DataFrame({"x": [1], "y": [1], "g": ["a"]})
    p = (
        ggplot(df, aes("x", "y", hatch="g"))
        + geom_col(fill="white", alpha=0.2, color="red")
        + scale_hatch_manual(values=["//"])
        + theme_void()
    )
    pdf = BytesIO()
    with mpl.rc_context({"pdf.compression": 0}):
        p.draw().savefig(pdf, format="pdf")

    # Both pattern fills need the translucent graphics state. The bar
    # and key outlines retain their own opaque stroke.
    content = pdf.getvalue()
    states = re.findall(rb"(/\w+) gs [^/]*?/Pattern cs", content)
    assert len(states) == 2
    for state in states:
        assert state + b" << /Type /ExtGState /CA 0.2 /ca 0.2 >>" in content
    assert b"/CA 1 /ca 0.2" in content


@pytest.mark.parametrize("scale", ["default", "manual", "inferred"])
def test_bar_hatch_continuous_raises(scale: str) -> None:
    df = DataFrame({"x": [1, 1], "g": [1, 2], "h": ["a", "b"]})
    p = ggplot(df, aes(x="x"))
    if scale == "manual":
        p += scale_hatch_manual(values=["/"])
    elif scale == "inferred":
        p += geom_bar(aes(hatch="h"))
    p += geom_bar(aes(hatch="g"))
    with pytest.raises(
        PlotnineError, match="continuous variable cannot be mapped to hatch"
    ):
        p.draw()


def test_col_just():
    data = DataFrame({"x": range(1, 4), "y": range(1, 4)})
    p = (
        ggplot(data, aes("x", "y"))
        + geom_col(just=0, fill="red", width=1 / 3)  # left
        + geom_col(just=1, fill="blue", width=1 / 3)  # right
        + geom_col(just=0.5, fill="green", width=1 / 3, alpha=0.7)  # center
    )
    assert p == "col_just"


def test_histogram_count():
    p = ggplot(data, aes("x")) + geom_histogram(aes(fill="factor(z)"), bins=n)

    assert p == "histogram-count"


def test_scale_transformed_breaks():
    data = DataFrame({"x": np.repeat(range(1, 5), range(1, 5))})
    p = ggplot(data, aes("x")) + geom_histogram(breaks=[1, 2.5, 4])
    out1 = nw.from_native(p.layer_data())
    out2 = nw.from_native((p + scale_x_sqrt()).layer_data())
    np.testing.assert_allclose(out1["xmin"], [1, 2.5])
    np.testing.assert_allclose(out2["xmin"], np.sqrt([1, 2.5]))


def test_stat_count_int():
    data = DataFrame({"x": ["a", "b"], "weight": [1, 2]})

    p = (
        ggplot(data)
        + aes(x="x", weight="weight", fill="x")
        + geom_bar()
        + geom_text(aes(label=after_stat("count")), stat="count")
    )

    assert p == "stat-count-int"


def test_stat_count_float():
    data = DataFrame({"x": ["a", "b"], "weight": [1.5, 2.5]})

    p = (
        ggplot(data)
        + aes(x="x", weight="weight", fill="x")
        + geom_bar()
        + geom_text(aes(label=after_stat("count")), stat="count")
    )

    assert p == "stat-count-float"


def test_freedman_diaconis_bins():
    a1 = np.arange(1, 98, dtype=float)
    a2 = np.arange(100, dtype=float)
    a2[[0, 99]] = np.nan
    iqr1 = freedman_diaconis_bins(a1)
    iqr2 = freedman_diaconis_bins(a2)
    assert iqr1 == iqr2


def test_histogram_weights():
    data = DataFrame(
        {
            "x": list(range(1, 6)),
            "w": list(range(1, 6)),
        }
    )

    p = ggplot(data, aes("x", weight="w")) + geom_histogram(bins=5)
    assert p == "histogram_weights"


@pytest.mark.parametrize(
    "params",
    [
        {"breaks": [1, 2, 3]},
        {"binwidth": 1, "boundary": 1},
    ],
)
def test_histogram_closed_includes_outer_edges(params) -> None:
    data = DataFrame({"x": [1, 2, 2, 3, 3, 3]})
    p = ggplot(data, aes("x"))
    right = p + geom_histogram(closed="right", **params)
    left = p + geom_histogram(closed="left", **params)
    assert list(right.layer_data()["count"]) == [3, 3]
    assert list(left.layer_data()["count"]) == [1, 5]


@pytest.mark.parametrize("breaks", [[0, 2, 1, 3], [0, 1, 1, 2]])
def test_invalid_histogram_breaks(breaks: list[int]) -> None:
    p = ggplot(data, aes("x")) + geom_histogram(breaks=breaks)
    with pytest.raises(PlotnineError, match="strictly increasing"):
        p.build()
