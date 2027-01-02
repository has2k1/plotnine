import numpy as np
import pytest

from plotnine import (
    aes,
    coord_flip,
    facet_grid,
    geom_violin,
    ggplot,
    theme_bw,
)

from .data import DataFrame, mtcars

n = 4
m = 10
data = DataFrame(
    {
        "x": np.repeat([chr(65 + i) for i in range(n)], m),
        "y": (
            [1, 2, 3, 4, 5, 6, 7, 8, 9, 10]
            + [-2, 2, 3, 4, 5, 6, 7, 8, 9, 12]
            + [-7, -5, 3, 4, 5, 6, 7, 8, 12, 15]
            + [1, 2, 3, 4, 5, 8, 8, 8, 9, 10]
        ),
    }
)


class TestAesthetics:
    p = (
        ggplot(data, aes("x"))
        + geom_violin(aes(y="y"), size=2)
        + geom_violin(data[: 2 * m], aes(y="y+25", fill="x"), size=2)
        + geom_violin(data[2 * m :], aes(y="y+25", color="x"), size=2)
        + geom_violin(data[2 * m :], aes(y="y+50", linetype="x"), size=2)
    )

    def test_aesthetics(self):
        assert self.p == "aesthetics"

    def test_aesthetics_coordatalip(self):
        assert self.p + coord_flip() == "aesthetics+coord_flip"


def test_scale():
    p = (
        ggplot(data, aes("x"))
        +
        # Red should envelop blue
        geom_violin(aes(y="y"), scale="width", color="red", fill="red", size=2)
        + geom_violin(
            aes(y="y"), scale="area", color="blue", fill="blue", size=2
        )
        + geom_violin(
            data[:36], aes(y="y+25"), scale="count", color="green", size=2
        )
        +
        # Yellow should envelop green
        geom_violin(
            aes(y="y+25"), scale="count", color="yellow", fill="yellow", size=2
        )
        + geom_violin(
            data[:36],
            aes(y="y+25"),
            scale="count",
            color="green",
            fill="green",
            size=2,
        )
    )
    assert p == "scale"


def test_quantiles_width_dodge():
    p = (
        ggplot(data, aes("x"))
        + geom_violin(aes(y="y"), draw_quantiles=[0.25, 0.75], size=2)
        + geom_violin(aes(y="y+25"), color="green", width=0.5, size=2)
        + geom_violin(aes(y="y+50", fill="factor(y%2)"), size=2)
    )
    assert p == "quantiles_width_dodge"


def test_quantiles_input_checks():
    with pytest.raises(ValueError):
        geom_violin(aes("x", "y"), draw_quantiles=True)
    with pytest.raises(TypeError):
        geom_violin(aes("x", "y"), draw_quantiles=["A", 0.25])
    with pytest.raises(ValueError):
        geom_violin(aes("x", "y"), draw_quantiles=[0.25, 1.25])
    with pytest.raises(ValueError):
        geom_violin(aes("x", "y"), draw_quantiles=[0.0])
    with pytest.raises(ValueError):
        geom_violin(aes("x", "y"), draw_quantiles=[1.0])
    g = geom_violin(aes("x", "y"), draw_quantiles=np.array([0.25, 0.25]))
    assert isinstance(g.params["draw_quantiles"], np.ndarray)
    g = geom_violin(aes("x", "y"), draw_quantiles=0.5)
    assert isinstance(g.params["draw_quantiles"], np.ndarray)


def test_no_trim():
    p = ggplot(data, aes("x")) + geom_violin(aes(y="y"), trim=False, size=2)
    assert p == "no_trim"


def test_style():
    p = (
        ggplot(data, aes("x"))
        + geom_violin(aes(y="y"), style="right")
        + geom_violin(aes(y="y+25"), style="left")
    )
    assert p == "style"


def test_style_alternating():
    p = (
        ggplot(data, aes("x"))
        + geom_violin(aes(y="y"), style="right-left", fill="green")
        + geom_violin(aes(y="y+25"), style="left-right", fill="yellow")
    )
    assert p == "style_alternating"


def test_style_input_checks():
    with pytest.raises(ValueError):
        geom_violin(aes("x", "y"), style=True)
    with pytest.raises(ValueError):
        geom_violin(aes("x", "y"), style=1)
    with pytest.raises(ValueError):
        geom_violin(aes("x", "y"), style="up")


def test_scales_free():
    # GH655
    p = (
        ggplot(mtcars, aes(x="factor(cyl)", y="mpg"))
        + geom_violin()
        + facet_grid("am", "'column'", scales="free")
    )
    assert p == "scales_free"


def test_overlap():
    p = ggplot(data, aes("x")) + geom_violin(
        aes(y="y", fill="x"), position="identity", width=2
    )

    assert p == "overlap"


def test_quantile_aesthetics():
    p = ggplot(data, aes("x")) + geom_violin(
        aes(y="y"),
        size=0.5,
        draw_quantiles=[0.25, 0.5, 0.75],
        quantile_size=1,
        quantile_color=(0.9, 0.2, 0.8),
        quantile_linetype=(0, (4, 4, 1, 4)),
    )
    assert p == "quantile_aesthetics"


def test_violin_without_x():
    # stat_ydensity adds an x when there is none
    df = DataFrame({"y": [1, 2, 2, 3, 3, 3, 4, 4, 5]})
    p = ggplot(df, aes(y="y")) + geom_violin()
    p.draw_test()


def test_violin_ignores_inherited_hatch() -> None:
    p = ggplot(data, aes("x", "y", hatch="x")) + geom_violin()
    assert not any(c.get_hatch() for c in p.draw().axes[0].collections)


def _violin_artist_zorders(ax) -> list[float]:
    artists = [*ax.collections, *ax.lines, *ax.patches]
    return [artist.get_zorder() for artist in artists]


def test_ungrouped_numeric_x() -> None:
    # #1196: a single violin with numeric x and no discrete group
    df = DataFrame({"x": np.ones(m), "y": np.linspace(-2, 2, m)})
    p = (
        ggplot(df, aes("x", "y"))
        + geom_violin(
            fill="#4c72b0",
            color="#1b365d",
            size=1,
            draw_quantiles=[0.25, 0.5, 0.75],
            quantile_color="white",
            quantile_size=1,
        )
        + theme_bw()
    )
    assert p == "ungrouped_numeric_x"


def test_ungrouped_zorder() -> None:
    # #1196: ungrouped violins must stay in [zorder, zorder + 1)
    df = DataFrame({"x": np.ones(m), "y": np.linspace(-2, 2, m)})
    quantiles = [0.25, 0.5, 0.75]

    p = ggplot(df, aes("x", "y")) + geom_violin(draw_quantiles=quantiles)
    ax = p.draw().axes[0]
    ungrouped_zorders = _violin_artist_zorders(ax)
    assert ungrouped_zorders
    assert all(z == pytest.approx(1.9) for z in ungrouped_zorders)
    assert all(z > ax.xaxis.get_zorder() for z in ungrouped_zorders)
    assert all(1 <= z < 2 for z in ungrouped_zorders)

    p_group = ggplot(df, aes("x", "y", group=1)) + geom_violin(
        draw_quantiles=quantiles
    )
    grouped_zorders = _violin_artist_zorders(p_group.draw().axes[0])
    assert grouped_zorders == ungrouped_zorders

    p_cat = ggplot(data, aes("x", "y")) + geom_violin(draw_quantiles=quantiles)
    cat_zorders = sorted(set(_violin_artist_zorders(p_cat.draw().axes[0])))
    expected_cat = [1 + 0.9 / g for g in range(1, n + 1)]
    assert cat_zorders == pytest.approx(sorted(expected_cat))

    p_layers = (
        ggplot(data, aes("x", "y"))
        + geom_violin()
        + geom_violin(aes(x=1), data=df)
    )
    layer_zorders = _violin_artist_zorders(p_layers.draw().axes[0])
    first_layer = [z for z in layer_zorders if z < 2]
    second_layer = [z for z in layer_zorders if z >= 2]
    assert first_layer
    assert second_layer
    assert max(first_layer) < min(second_layer)
    assert all(2 <= z < 3 for z in second_layer)
