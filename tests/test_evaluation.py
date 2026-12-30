from types import SimpleNamespace
from typing import Any

import narwhals as nw
import numpy as np
import pandas as pd
import polars as pl
import pytest
from narwhals import Implementation

from plotnine import _frame as frame
from plotnine import aes, geom_point, ggplot
from plotnine.exceptions import PlotnineError
from plotnine.mapping import Environment
from plotnine.mapping.evaluation import evaluate

BACKENDS = [Implementation.PANDAS, Implementation.POLARS]


@pytest.fixture(params=BACKENDS, ids=["pandas", "polars"])
def data(request):
    return frame.new(
        {
            "x": [1.0, 2.0, 3.0, 4.0],
            "g": ["b", "a", "b", "c"],
        },
        backend=request.param,
    )


def ev(aesthetics, data):
    env = Environment.capture(1)
    return evaluate(aesthetics, data, env)


def test_column_name(data):
    res = ev({"y": "x"}, data)
    assert res["y"].to_list() == [1, 2, 3, 4]


def test_narwhals_expression(data):
    res = ev({"y": nw.col("x") * 2, "z": nw.col("x").mean()}, data)
    assert res["y"].to_list() == [2, 4, 6, 8]
    # Aggregations are broadcast
    assert res["z"].to_list() == [2.5] * 4


@pytest.fixture(params=["pandas", "polars", "pyarrow"])
def native_data(request: pytest.FixtureRequest) -> Any:
    values = {"x": [1, 2, 3]}
    if request.param == "pyarrow":
        return pytest.importorskip("pyarrow").table(values)
    if request.param == "polars":
        return pl.DataFrame(values)
    return pd.DataFrame(values)


def test_callback_error(native_data: Any) -> None:
    error = ValueError("invalid input")
    calls = []

    def f(x: Any) -> np.ndarray:
        calls.append(x)
        if not isinstance(x, np.ndarray):
            raise error
        return x

    p = ggplot(native_data, aes("x", "f(x)")) + geom_point()
    with pytest.raises(ValueError) as exc:
        p.layer_data()
    assert exc.value is error
    assert len(calls) == 1
    assert frame.as_series(calls[0]) is not None
    assert not isinstance(calls[0], nw.Series)


@pytest.mark.parametrize(
    ("expr", "expected"),
    [("f(x + 1)", [2, 3, 4]), ("f(np.log(x))", np.log([1, 2, 3]))],
)
def test_callback_argument(native_data: Any, expr: str, expected: Any) -> None:
    calls = []

    def f(x: Any) -> int:
        calls.append(x)
        return len(x)

    p = ggplot(native_data, aes("x", expr)) + geom_point()
    layer = p.layer_data()
    assert layer["y"].to_numpy().tolist() == [3, 3, 3]
    assert len(calls) == 1
    assert type(calls[0]) is type(layer["x"])
    np.testing.assert_allclose(calls[0], expected)


def test_callback_lookup(data: nw.DataFrame) -> None:
    calls = []

    def log(x: Any) -> Any:
        calls.append(type(x))
        return x

    def evaluate_with(np: Any) -> nw.DataFrame:
        def f(x: Any) -> Any:
            return x

        return ev({"y": "f(np.log(x))"}, data)

    first = evaluate_with(np)
    second = evaluate_with(SimpleNamespace(log=log))
    assert first["y"][0] == 0
    assert second["y"][0] == 1
    assert calls == [type(data["x"].to_native())]


def test_string_arithmetic(data: nw.DataFrame) -> None:
    multiplier = 10  # noqa: F841
    res = ev({"y": "np.log(x) + x * multiplier", "z": "x - x.mean()"}, data)
    assert np.allclose(
        res["y"].to_numpy(), np.log([1, 2, 3, 4]) + np.array([1, 2, 3, 4]) * 10
    )
    assert res["z"].to_list() == [-1.5, -0.5, 0.5, 1.5]
    # The result is in the same library as the data
    assert res.implementation == data.implementation


def test_string_reductions(data: nw.DataFrame) -> None:
    res = ev({"y": "x / np.sum(x)"}, data)
    assert res["y"].to_list() == pytest.approx([0.1, 0.2, 0.3, 0.4])

    res = ev({"y": "len(x)"}, data)
    assert res["y"].to_list() == [4] * 4


def test_native_api():
    pdf = frame.normalise(pd.DataFrame({"s": ["a", "b"]}))
    res = ev({"y": "s.str.upper()"}, pdf)
    assert res["y"].to_list() == ["A", "B"]

    pldf = frame.normalise(pl.DataFrame({"s": ["a", "b"]}))
    res = ev({"y": "s.str.to_uppercase()"}, pldf)
    assert res["y"].to_list() == ["A", "B"]


def test_constants_and_values(data):
    res = ev({"y": "'red'", "z": [4, 3, 2, 1], "w": 5}, data)
    assert res["y"].to_list() == ["red"] * 4
    assert res["z"].to_list() == [4, 3, 2, 1]
    assert res["w"].to_list() == [5] * 4


def test_no_data():
    empty = frame.new(backend=Implementation.POLARS)
    res = ev({"x": [1, 2, 3], "y": 2}, empty)
    assert res.shape == (3, 2)
    res = ev({"y": 2}, empty)
    assert res.shape == (1, 1)


def test_bad_expression(data):
    with pytest.raises(PlotnineError, match="Could not evaluate"):
        ev({"y": "undefined_variable + x"}, data)

    with pytest.raises(PlotnineError, match="same length"):
        ev({"y": [1, 2]}, data)


def test_factor(data: nw.DataFrame) -> None:
    res = ev({"c": "factor(g)"}, data)
    assert frame.is_categorical(res["c"])
    assert frame.levels(res["c"]) == ["a", "b", "c"]

    res = ev({"c": "factor(x, categories=[4.0, 3.0, 2.0, 1.0])"}, data)
    assert [str(v) for v in frame.levels(res["c"])] == [
        "4.0",
        "3.0",
        "2.0",
        "1.0",
    ]


def test_nested_factor(data: nw.DataFrame) -> None:
    expr = "factor(g, categories=['b', 'a', 'c', 'd'])"
    res = ev(
        {"y": "factor(g) == 'b'", "z": f"reorder({expr}, x, ascending=False)"},
        data,
    )
    assert res["y"].to_list() == [True, False, True, False]
    assert frame.levels(res["z"]) == ["c", "b", "a"]


def test_ordered_categorical_colour() -> None:
    from plotnine import scale_color_discrete, scale_color_ordinal

    g = pd.Categorical(["a", "b", "a"], categories=["b", "a"], ordered=True)
    df = pd.DataFrame({"x": [1, 2, 3], "y": [1, 1, 1], "g": g})
    p = ggplot(df, aes("x", "y"))
    direct = (p + geom_point(aes(color="g"))).build()
    assert isinstance(direct.scales.get_scales("color"), scale_color_ordinal)
    expected = direct.layers[0].data["color"].to_list()

    for expr in (
        "factor(g)",
        "factor(factor(g, ordered=True))",
        "reorder(g, y)",
    ):
        built = (p + geom_point(aes(color=expr))).build()
        assert isinstance(
            built.scales.get_scales("color"), scale_color_ordinal
        )
        assert built.layers[0].data["color"].to_list() == expected

    nominal = (p + geom_point(aes(color="factor(g, ordered=False)"))).build()
    scale = nominal.scales.get_scales("color")
    assert isinstance(scale, scale_color_discrete)
    assert list(scale.final_limits) == ["b", "a"]


def test_reorder_nullable_integers() -> None:
    df = pd.DataFrame(
        {"k": pd.Series([1, pd.NA, 2], dtype="Int64"), "y": [3, 2, 1]}
    )
    result = ev({"x": "reorder(k, y)"}, nw.from_native(df))
    assert frame.levels(result["x"]) == [2, 1]
    assert frame.is_missing(result["x"]).to_list() == [False, True, False]


def test_reorder(data):
    res = ev({"c": "reorder(g, x)"}, data)
    # a=2, b=(1+3)/2=2, c=4; ties are broken by the category order
    assert frame.levels(res["c"]) == ["a", "b", "c"]
    res = ev({"c": "reorder(g, -x)"}, data)
    assert frame.levels(res["c"]) == ["c", "a", "b"]


def test_after_stat_column_preserves_factor_keys() -> None:
    from plotnine import after_stat, scale_color_discrete, scale_color_manual

    df = pl.DataFrame({"k": [1, 2, 1]})
    p = ggplot(df, aes("k", "k", fill="factor(k)"))
    palette = scale_color_manual(values={1: "red", 2: "blue"})
    fill = nw.col("fill")
    for expr in ("fill", fill, fill.alias("key").alias("color")):
        points = p + geom_point(aes(color=after_stat(expr)))
        scale = points.build().scales.get_scales("color")
        assert isinstance(scale, scale_color_discrete)
        assert list(scale.final_limits) == [1, 2]
        assert (points + palette).layer_data()["color"].to_list() == [
            "red",
            "blue",
            "red",
        ]

    changed = (fill.cast(nw.String) + "!").alias("color")
    points = p + geom_point(aes(color=after_stat(changed)))
    scale = points.build().scales.get_scales("color")
    assert scale is not None and list(scale.final_limits) == ["1!", "2!"]


def test_independent_categorical_mappings() -> None:
    from plotnine import (
        aes,
        after_stat,
        facet_wrap,
        geom_point,
        ggplot,
        scale_color_discrete,
        scale_color_ordinal,
        scale_fill_discrete,
    )
    from plotnine.mapping._eval_environment import factor  # noqa: F401

    df = pl.DataFrame(
        {
            "x": [1, 2, 3],
            "z": pl.Series(["a", "b", "a"], dtype=pl.Enum(["b", "a"])),
        }
    )
    p = ggplot(df, aes("x", "x"))
    nominal = "factor(z, ordered=False)"
    colour = geom_point(aes(color="z"))
    control = (p + colour).build()
    assert isinstance(control.scales.get_scales("color"), scale_color_ordinal)
    expected = control.layers[0].data["color"].to_list()

    same_layer = (p + geom_point(aes(color="z", fill=nominal))).build()
    fill = same_layer.scales.get_scales("fill")
    assert isinstance(fill, scale_fill_discrete)
    assert list(fill.final_limits) == ["b", "a"]
    copy = after_stat("fill")
    earlier_fill = p + geom_point(aes(fill=nominal)) + colour
    later_shape = (
        p
        + geom_point(aes(fill="z", color=copy))
        + geom_point(aes(shape=nominal))
    )
    faceted = p + colour + facet_wrap(nominal)
    for built, i in [
        (same_layer, 0),
        (earlier_fill.build(), 1),
        (later_shape.build(), 0),
        (faceted.build(), 0),
    ]:
        assert isinstance(
            built.scales.get_scales("color"), scale_color_ordinal
        )
        assert built.layers[i].data.sort("x")["color"].to_list() == expected

    copied = (p + geom_point(aes(fill=nominal, color=copy))).build()
    assert isinstance(copied.scales.get_scales("color"), scale_color_discrete)


def test_reorder_missing_summaries() -> None:
    data = pd.DataFrame(
        {
            "g": pd.Categorical(list("abcde"), categories=list("edcba")),
            "y": [3, np.nan, 1, np.nan, 1],
        }
    )
    result = ev(
        {"x": "reorder(g, y)", "z": "reorder(g, y, ascending=False)"},
        nw.from_native(data),
    )
    assert frame.levels(result["x"]) == ["e", "c", "a", "d", "b"]
    assert frame.levels(result["z"]) == ["a", "e", "c", "d", "b"]


def test_reorder_summary_inputs() -> None:
    data = pd.DataFrame(
        {"g": list("aabbbb"), "y": [-1, 1, -1.1, -1.1, 1.1, 1.1]},
        index=range(10, 16),
    )
    result = ev(
        {
            "x": "reorder(g, y, fun=lambda v: v.iloc[0])",
            "y": "reorder(g, y, fun=lambda v: v.std())",
            "z": "reorder(g, np.asarray(y), fun=lambda v: v.std())",
        },
        nw.from_native(data),
    )
    assert frame.levels(result["x"]) == ["b", "a"]
    assert frame.levels(result["y"]) == ["b", "a"]
    assert frame.levels(result["z"]) == ["a", "b"]
