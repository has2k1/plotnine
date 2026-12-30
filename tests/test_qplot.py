from typing import Any

import narwhals as nw
import numpy as np
import pytest

from plotnine import geom_bar, geom_histogram, qplot
from plotnine.exceptions import PlotnineWarning

from .data import DataFrame


def test_scalars():
    p = qplot(x=2, y=3)
    assert p == "scalars"


def test_arrays():
    p = qplot(x=np.arange(5), y=np.arange(5))
    assert p == "arrays"


def test_string_arrays():
    p = qplot(x="np.arange(5)", y="np.arange(5)")
    assert p == "string-arrays"


def test_range():
    p = qplot(x=range(5), y=range(5))

    assert p == "range"


def test_onlyx():
    p = qplot(x="np.arange(5)")
    with pytest.warns(PlotnineWarning):
        assert p == "onlyx"


@pytest.mark.parametrize(
    "x, geom",
    [
        ("vehicle speed", geom_histogram),
        ("speed * 2", geom_histogram),
        (nw.col("vehicle speed"), geom_histogram),
        (nw.col("vehicle speed") * 2, geom_histogram),
        (nw.col("type"), geom_bar),
    ],
)
def test_auto_geom_from_mapping(x: str | nw.Expr, geom: type) -> None:
    data = DataFrame(
        {
            "vehicle speed": [12, 23, 34],
            "speed": [1, 2, 3],
            "type": ["a", "b", "b"],
        }
    )
    p = qplot(x, data=data, bins=3)
    assert type(p.layers[0].geom) is geom
    assert sum(p.layer_data()["count"]) == 3


def test_auto_geom_callback_error() -> None:
    error = NameError("missing in callback")

    def f(x: Any) -> None:
        raise error

    with pytest.raises(NameError) as exc:
        qplot("f(x)", data=DataFrame({"x": [1, 2, 3]}))
    assert exc.value is error


def test_onlyy():
    p = qplot(y=np.arange(5))

    assert p == "onlyy"


def test_sample():
    p = qplot(sample="np.arange(5)")
    assert p == "sample"


def test_xlim():
    p = qplot(x="np.arange(5)", y="np.arange(5)", xlim=(-10, 10))
    assert p == "xlim"


def test_ylim():
    p = qplot(x="np.arange(5)", y="np.arange(5)", ylim=(-10, 10))
    assert p == "ylim"


def test_multiple_geoms():
    n = 3
    m = 10
    # n stairs of points, each m points high
    data = DataFrame(
        {"x": np.repeat(range(n), m), "y": np.linspace(0, n, n * m)}
    )
    p = qplot("factor(x)", "y", data=data, geom=("boxplot", "point"))
    assert p == "multiple_geoms"


def test_series_labelling():
    data = DataFrame(
        {
            "x_axis_label": [1, 2, 3],
            "y_axis_label": [1, 2, 3],
            "color_label": ["a", "b", "c"],
        }
    )
    p = qplot(
        data["x_axis_label"], data["y_axis_label"], color=data["color_label"]
    )
    assert p == "series_labelling"


def test_expression_colour_label() -> None:
    data = DataFrame({"x": [1, 2, 3], "y": [1, 1, 2], "z": [3, 4, 8]})
    p = qplot(
        "x",
        "y",
        data=data,
        color=nw.col("z"),
        xlab="X",
        ylab="Y",
        main="Points",
    )
    p.draw_test()  # pyright: ignore[reportAttributeAccessIssue]
    ((_, guide),) = p.guides._lookup.values()
    assert guide.title == "z"
    assert (p.labels.x, p.labels.y, p.labels.title) == ("X", "Y", "Points")


def test_y_mapping_without_x() -> None:
    data = DataFrame({"speed": [30, 40, 50]})
    for y in ("speed", nw.col("speed")):
        p = qplot(y=y, data=data)
        p.draw_test()  # pyright: ignore[reportAttributeAccessIssue]
        assert p.built.layers[0].data["x"].to_list() == [0, 1, 2]
        assert p.labels.y == "speed"

    p = qplot(y=data["speed"], xlab="Index", ylab="Speed")
    assert (p.labels.x, p.labels.y) == ("Index", "Speed")
