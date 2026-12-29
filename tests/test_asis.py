import pandas as pd

from plotnine import (
    I,
    aes,
    annotate,
    coord_flip,
    geom_hline,
    geom_label,
    geom_point,
    geom_vline,
    ggplot,
)
from plotnine.data import mtcars

colours = ["red", "green", "blue", "red"]
data = pd.DataFrame(
    {"x": [1, 2, 3, 4], "y": [1, 4, 9, 16], "c": ["a", "b", "a", "b"]}
)


def test_literal_colours():
    my_colours = pd.cut(
        mtcars["wt"], 3, labels=["red", "blue", "green"]
    ).to_list()
    p = ggplot(mtcars, aes("wt", "mpg")) + geom_point(
        aes(colour=I(my_colours)), size=3
    )
    assert p == "literal_colours"


def test_annotate():
    p = (
        ggplot(mtcars, aes("wt", "mpg"))
        + geom_point(colour="grey")
        + annotate(
            "text",
            label="Text in the middle",
            x=I(0.5),
            y=I(0.5),
            size=12,
        )
    )
    assert p == "annotate"


def test_annotate_coord_flip():
    p = (
        ggplot(mtcars, aes("wt", "mpg"))
        + geom_point(colour="grey")
        + annotate("label", label="90/10", x=I(0.9), y=I(0.1), size=12)
        + coord_flip()
    )
    assert p == "annotation_coord_flip"


def test_asis_in_mapping():
    p = (
        ggplot(mtcars)
        + geom_point(aes("wt", "mpg", colour="factor(cyl)"))
        + geom_label(
            aes(x="I(x)", y="I(y)", label="label"),
            pd.DataFrame({"x": [0.5], "y": [0.9], "label": ["a label"]}),
        )
    )
    assert p == "asis_in_mapping"


def test_reference_line_intercepts() -> None:
    points = pd.DataFrame({"x": [10, 20], "y": [10, 20]})
    p = ggplot(points, aes("x", "y")) + geom_point()
    for value, position, limits in [
        (I(0.5), 15, (9.5, 20.5)),
        (0, 0, (-1, 21)),
    ]:
        built = (
            p + geom_hline(yintercept=value) + geom_vline(xintercept=value)
        ).build()
        panel = built.layout.panel_params[0]
        assert panel.x.range == panel.y.range == limits
        assert built.layers[1].data["yintercept"].to_list() == [position]
        assert built.layers[2].data["xintercept"].to_list() == [position]


def test_asis_values():
    import numpy as np

    from plotnine.mapping._asis import AsIs

    a = I([1, 2, 3])
    assert isinstance(a, AsIs)
    assert I(a) is a
    assert len(a) == 3
    assert list(a) == [1, 2, 3]
    assert a[0] == 1
    assert isinstance(a[1:], AsIs)
    assert np.asarray(a).tolist() == [1, 2, 3]

    # Comparisons give plain boolean arrays
    b = I([1, 0, 3])
    assert (a == b).tolist() == [True, False, True]
    assert (a != b).tolist() == [False, True, False]
    assert (a > b).tolist() == [False, True, False]
    assert (a >= 2).tolist() == [False, True, True]
    assert (a < 2).tolist() == [True, False, False]
    assert (a <= 1).tolist() == [True, False, False]

    # Strings can hold missing values
    assert I(["a", "b"]).dtype == object
