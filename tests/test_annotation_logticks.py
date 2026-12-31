import numpy as np
import pytest
from mizani.transforms import label_log, log_trans

from plotnine import (
    aes,
    annotation_logticks,
    coord_flip,
    coord_trans,
    element_line,
    facet_wrap,
    geom_point,
    ggplot,
    scale_x_continuous,
    scale_x_log10,
    scale_y_log10,
    theme,
)
from plotnine.exceptions import PlotnineWarning

from .data import DataFrame

data = DataFrame({"x": 10 ** np.arange(4)})


def test_annotation_logticks():
    # The grid should align with the logticks
    p = (
        ggplot(data, aes("x", "x"))
        + annotation_logticks(sides="b", size=0.75)
        + geom_point()
        + scale_x_log10()
        + scale_y_log10()
        + theme(
            panel_grid_minor=element_line(color="green"),
            panel_grid_major=element_line(color="red"),
        )
    )
    assert p == "annotation_logticks"


def test_annotation_logticks_coord_trans():
    # Major grid lines and long log ticks must coincide.
    p = (
        ggplot(data, aes("x", "x"))
        + annotation_logticks(sides="b", size=0.75)
        + geom_point()
        + scale_x_continuous(breaks=[1, 10, 100, 1000])
        + coord_trans(x="log10")
        + theme(panel_grid_major=element_line(color="red"))
    )
    with pytest.warns(PlotnineWarning):
        assert p == "annotation_logticks_coord_trans"


def test_annotation_logticks_faceting():
    n = len(data)
    data2 = DataFrame(
        {"x": np.hstack([data["x"], data["x"]]), "g": list("a" * n + "b" * n)}
    )
    p = (
        ggplot(data2)
        + annotation_logticks(sides="b", size=0.75)
        + geom_point(aes("x", "x"))
        + scale_x_log10()
        + scale_y_log10()
        + facet_wrap("g")
        + theme(
            panel_grid_minor=element_line(color="green"),
            panel_grid_major=element_line(color="red"),
        )
    )

    assert p == "annotation_logticks_faceting"


def test_annotation_logticks_coord_flip():
    p = (
        ggplot(data, aes("x", "x"))
        + annotation_logticks(sides="b", size=0.75)
        + geom_point()
        + scale_x_log10()
        + scale_y_log10()
        + coord_flip()
        + theme(
            panel_grid_minor=element_line(color="green"),
            panel_grid_major=element_line(color="red"),
        )
    )

    assert p == "annotation_logticks_coord_flip"


def test_annotation_logticks_coord_flip_discrete():
    data2 = DataFrame({"x": [0.1, 100.0], "discrete": ["A0", "A100"]})
    p = (
        ggplot(data2, aes("discrete", "x"))
        + annotation_logticks(sides="l", size=0.75)
        + geom_point()
        + scale_y_log10()
        + coord_flip()
        + theme(
            panel_grid_minor=element_line(color="green"),
            panel_grid_major=element_line(color="red"),
        )
    )

    assert p == "annotation_logticks_coord_flip_discrete"


def test_annotation_logticks_coord_flip_discrete_bottom():
    data2 = DataFrame({"x": [0.1, 100.0], "discrete": ["A0", "A100"]})
    p = (
        ggplot(data2, aes("x", "discrete"))
        + annotation_logticks(sides="b", size=0.75)
        + geom_point()
        + scale_x_log10()
        + coord_flip()
        + theme(
            panel_grid_minor=element_line(color="green"),
            panel_grid_major=element_line(color="red"),
        )
    )

    assert p == "annotation_logticks_coord_flip_discrete_bottom"


def test_annotation_logticks_base_8():
    base = 8
    data = DataFrame({"x": base ** np.arange(4)})
    # The grid should align with the logticks
    p = (
        ggplot(data, aes("x", "x"))
        + annotation_logticks(sides="b", size=0.75)
        + geom_point()
        + scale_x_continuous(
            trans=log_trans(base=base),
            labels=label_log(base=base, mathtex=True),
        )
        + theme(
            panel_grid_minor=element_line(color="green"),
            panel_grid_major=element_line(color="red"),
        )
    )

    assert p == "annotation_logticks_base_8"


def test_annotation_logticks_base_5():
    base = 5
    data = DataFrame({"x": base ** np.arange(4)})
    # The grid should align with the logticks, and the logticks
    # should not have a midpoint
    p = (
        ggplot(data, aes("x", "x"))
        + annotation_logticks(sides="b", size=0.75)
        + geom_point()
        + scale_x_continuous(trans=log_trans(base=base))
        + theme(
            panel_grid_minor=element_line(color="green"),
            panel_grid_major=element_line(color="red"),
        )
    )

    assert p == "annotation_logticks_base_5"


def test_wrong_bases():
    # x axis not transformed
    p = (
        ggplot(data, aes("x", "x"))
        + annotation_logticks(sides="b", size=0.75, base=10)
        + geom_point()
    )

    with pytest.warns() as rec:
        p.draw_test()
        rec.pop(PlotnineWarning)
        rec.pop(RuntimeWarning)

    # x axis not transform, but ticks requested for a different base
    p = (
        ggplot(data, aes("x", "x"))
        + annotation_logticks(sides="b", size=0.75, base=10)
        + scale_x_continuous(trans=log_trans(8))
        + geom_point()
    )

    with pytest.warns(PlotnineWarning):
        p.draw_test()

    # x axis is discrete
    data2 = DataFrame(
        {"x": data["x"], "discrete": [str(a) for a in data["x"]]}
    )
    p = (
        ggplot(data2, aes("discrete", "x"))
        + annotation_logticks(sides="b", size=0.75, base=None)
        + geom_point()
    )

    with pytest.warns(PlotnineWarning):
        p.draw_test()

    # y axis is discrete
    p = (
        ggplot(data2, aes("x", "discrete"))
        + annotation_logticks(sides="l", size=0.75, base=None)
        + geom_point()
    )

    with pytest.warns() as rec:
        p.draw_test()

    # x axis is discrete + coord flip.
    p = (
        ggplot(data2, aes("discrete", "x"))
        + annotation_logticks(sides="b", size=0.75, base=None)
        + geom_point()
        + coord_flip()
    )

    with pytest.warns(PlotnineWarning):
        p.draw_test()

    # y axis is discrete + coord_flip
    p = (
        ggplot(data2, aes("x", "discrete"))
        + annotation_logticks(sides="l", size=0.75, base=None)
        + geom_point()
        + coord_flip()
    )

    with pytest.warns(PlotnineWarning):
        p.draw_test()
