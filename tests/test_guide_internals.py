import warnings
from importlib import import_module

import pandas as pd
import pytest
from matplotlib.text import Text

from plotnine import (
    I,
    aes,
    after_scale,
    expand_limits,
    geom_bar,
    geom_blank,
    geom_line,
    geom_point,
    ggplot,
    guide_legend,
    guides,
    stage,
)

from .data import DataFrame, mpg, mtcars

data = DataFrame({"x": range(10), "y": range(10)})


def test_no_after_scale_warning():
    p = ggplot(mtcars, aes("wt", "mpg")) + geom_point()

    with warnings.catch_warnings():
        warnings.simplefilter("error")
        p.draw_test()  # type: ignore


def test_after_scale_positional_aesthetic_with_legend():
    # A staged positional aesthetic cannot appear in the legend key
    # data, so building the legend must not attempt to evaluate it
    p = ggplot(mpg, aes("drv", "displ", color="drv")) + geom_point(
        aes(x=stage("drv", after_scale="x"))
    )

    with warnings.catch_warnings():
        warnings.simplefilter("error")
        p.draw_test()  # pyright: ignore[reportAttributeAccessIssue]


def test_hatch_guide() -> None:
    df = DataFrame({"x": [1, 2], "group": ["a", "b"], "pattern": ["u", "v"]})
    p = ggplot(df, aes("x", fill="group", hatch="pattern")) + geom_bar()

    hidden = (p + guides(hatch=False)).draw()
    labels = {text.get_text() for text in hidden.findobj(Text)}
    assert "group" in labels
    assert "pattern" not in labels

    custom = (p + guides(hatch=guide_legend(title="Texture"))).draw()
    assert "Texture" in {text.get_text() for text in custom.findobj(Text)}


def test_expand_hatch_limits() -> None:
    df = DataFrame({"x": [1, 2], "pattern": ["a", "b"]})
    p = (
        ggplot(df, aes("x", hatch="pattern"))
        + geom_bar()
        + geom_blank(data=DataFrame({"x": [3]}))
        + expand_limits(hatch=["extra"])
    )
    fig = p.draw()
    assert "extra" in {text.get_text() for text in fig.findobj(Text)}


def test_guide_legend_after_scale():
    def alphen(series, a):
        ha = f"{round(a * 255):#04X}"[2:]
        return [f"{hex_color}{ha}" for hex_color in series]

    data = DataFrame({"var1": [1, 2, 2, 3, 3, 3, 4, 4, 4, 4, 5, 5, 5, 5, 5]})
    p = (
        ggplot(
            data,
            aes(
                "var1",
                color="factor(var1)",
                fill=after_scale("alphen(color, .5)"),
            ),
        )
        + geom_bar()
    )

    assert p == "guide_legend_after_scale"


def test_point_and_legend_backend(pytestconfig: pytest.Config) -> None:
    expected = import_module(pytestconfig.getoption("--backend")).DataFrame
    p = ggplot(data, aes("x", "y", color="factor(x)")) + geom_point()
    p.draw_test()  # pyright: ignore[reportAttributeAccessIssue]

    ((_, legend),) = p.guides._lookup.values()
    assert type(data) is expected
    assert type(p.built.layers[0].data.to_native()) is expected
    assert type(legend.key.to_native()) is expected


def test_legend_after_scale_uses_layer_backend() -> None:
    import polars as pl

    calls = []

    def upper(color: pl.Series) -> pl.Series:
        assert isinstance(color, pl.Series)
        calls.append(color.to_list())
        return color.str.to_uppercase()

    points = pl.DataFrame({"x": [1, 2], "y": [1, 2], "k": [1, 2]})
    p = ggplot(pd.DataFrame({"x": [1], "y": [2]})) + geom_point(
        aes("x", "y", color="factor(k)", fill=after_scale("upper(color)")),
        data=points,
    )
    p.draw_test()  # pyright: ignore[reportAttributeAccessIssue]
    assert len(calls) == 2
    assert calls[0] == calls[1]


def test_guide_legend_missing_value_for_shapes():
    data = DataFrame({"a": [1, 2, 3], "b": ["a", None, "z"]})
    p = ggplot(data, aes("a", "b")) + geom_point(aes(shape="b"), na_rm=True)
    assert p == "guide_legend_missing_value_for_shapes"


def test_literal_layer_does_not_join_another_layer_guide():
    # A layer with a literal colour has no scale of its own. Its glyph
    # must not join a guide trained from another layer's colour mapping.
    colours = ["red", "green", "blue", "red"]
    data = DataFrame(
        {"x": [1, 2, 3, 4], "y": [1, 4, 9, 16], "c": ["a", "b", "a", "b"]}
    )
    p = (
        ggplot(data, aes("x", "y"))
        + geom_point(aes(colour=I(colours)))
        + geom_line(aes(colour="c"))
    )
    p.draw_test()

    ((_, g),) = p.guides._lookup.values()
    contributing = [
        lp.layer.geom.__class__.__name__ for lp in g._layer_parameters
    ]
    assert contributing == ["geom_line"]


def test_guide_title_falls_back_to_a_layers_own_mapping():
    # A layer mapping supplies its default label only to the build result.
    p = ggplot(data) + geom_point(aes(x="x", y="y", color="x"))
    p.draw_test()

    ((_, g),) = p.guides._lookup.values()
    assert g.title == "x"


def test_colour_bar_without_an_inferred_title() -> None:
    import narwhals as nw

    from plotnine import labs
    from plotnine.exceptions import PlotnineWarning

    points = DataFrame({"x": [1, 2, 3], "y": [1, 1, 2]})
    p = (
        ggplot(points, aes("x", "y", color=nw.nth(0) - nw.nth(1)))
        + geom_point()
    )
    labelled = p + labs(color="Difference")

    with pytest.warns(PlotnineWarning, match="Cannot generate legend"):
        p.draw_test()  # pyright: ignore[reportAttributeAccessIssue]
    ((_, guide),) = p.guides._lookup.values()
    assert guide.theme.targets.legend_title is None

    labelled.draw_test()  # pyright: ignore[reportAttributeAccessIssue]
    ((_, guide),) = labelled.guides._lookup.values()
    title = guide.theme.targets.legend_title
    assert title is not None and title.get_text() == "Difference"
