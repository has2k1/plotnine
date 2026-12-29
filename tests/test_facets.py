import numpy as np
import pandas as pd
import pytest

from plotnine import (
    aes,
    annotate,
    facet_grid,
    facet_wrap,
    geom_abline,
    geom_path,
    geom_point,
    geom_smooth,
    ggplot,
)
from plotnine.data import mpg, mtcars

n = 10
data = pd.DataFrame(
    {
        "x": range(n),
        "y": range(n),
        "var1": np.repeat(range(n // 2), 2),
        "var2": np.tile(["a", "b"], n // 2),
    }
)
data["class"] = data["var1"]  # python keyword as column
data["g"] = data["var1"]  # variable as a column

g = ggplot(data, aes("x", "y")) + geom_point(
    aes(color="factor(var1)"), size=5, show_legend=False
)


# facet_wrap


def test_facet_wrap_one_var():
    p = g + facet_wrap("var1")
    p2 = g + facet_wrap("class")  # python keyword in formula
    p3 = g + facet_wrap("g")  # variable in formula
    assert p == "facet_wrap_one_var"
    assert p2 == "facet_wrap_one_var"
    assert p3 == "facet_wrap_one_var"


def test_integer_predictions_with_free_scales() -> None:
    df = pd.DataFrame(
        {"x": [1, 2, 4] * 2, "y": [1, 3, 2] * 2, "f": list("aaabbb")}
    )
    p = ggplot(df, aes("x", "y")) + geom_smooth(method="lm")
    for facets in (facet_wrap("f"), facet_wrap("f", scales="free_x")):
        predictions = (p + facets).build().layers[0].data
        assert predictions["x"].to_list() == [1, 2, 4] * 2


def test_facet_wrap_expression():
    p = g + facet_wrap("pd.cut(var1, (0, 2, 4), include_lowest=True)")
    assert p == "facet_wrap_expression"


def test_facet_wrap_two_vars():
    p = g + facet_wrap(["var1", "var2"])
    p2 = g + facet_wrap(["class", "var2"])  # python keyword in formula
    assert p == "facet_wrap_two_vars"
    assert p2 == "facet_wrap_two_vars"


def test_facet_wrap_label_both():
    p = g + facet_wrap(["var1", "var2"], labeller="label_both")
    assert p == "facet_wrap_label_both"


def test_facet_wrap_not_as_table():
    p = g + facet_wrap("var1", as_table=False)
    assert p == "facet_wrap_not_as_table"


def test_facet_wrap_direction_v():
    p = g + facet_wrap("var1", dir="v")
    assert p == "facet_wrap_direction_v"


def test_facet_wrap_not_as_table_direction_v():
    p = g + facet_wrap("var1", as_table=False, dir="v")
    assert p == "facet_wrap_not_as_table_direction_v"


# facet_grid


def test_facet_grid_one_by_one_var():
    p = g + facet_grid("var1", "var2")
    p2 = g + facet_grid("class", "var2")  # python keyword
    assert p == "facet_grid_one_by_one_var"
    assert p2 == "facet_grid_one_by_one_var"


def test_facet_grid_expression():
    p = g + facet_grid("var2", "pd.cut(var1, (0, 2, 4), include_lowest=True)")
    assert p == "facet_grid_expression"


def test_facet_grid_margins():
    p = g + facet_grid("var1", "var2", margins=True)
    assert p == "facet_grid_margins"


@pytest.mark.parametrize("colour", ["g", "factor(g)"])
def test_facet_grid_margin_colours(colour: str) -> None:
    import polars as pl

    from plotnine import scale_color_discrete, scale_fill_ordinal

    df = pl.DataFrame({"x": [1, 2], "g": [10, 2]})
    p = (
        ggplot(df, aes("x", "x"))
        + geom_point(aes(color=colour, fill="factor(g, ordered=True)"))
        + facet_grid("g", margins=True)
    )
    scales = p.build().scales
    colour_scale = scales.get_scales("color")
    fill_scale = scales.get_scales("fill")
    assert isinstance(colour_scale, scale_color_discrete)
    assert isinstance(fill_scale, scale_fill_ordinal)
    assert (
        colour_scale.final_limits
        == fill_scale.final_limits
        == (2, 10, "(all)")
    )


def test_facet_grid_scales_free_y():
    p = g + facet_grid("var1>2", "x%2", scales="free_y")
    assert p == "facet_grid_scales_free_y"


def test_facet_grid_formula_only_cols():
    p = g + facet_grid(cols="var1>2")
    assert p == "facet_grid_formula_only_cols"


def test_facet_grid_formula_only_rows():
    p = g + facet_grid(rows="var1>2")
    assert p == "facet_grid_formula_only_rows"


def test_facet_grid_scales_free_x():
    p = g + facet_grid("var1>2", "x%2", scales="free_x")
    assert p == "facet_grid_scales_free_x"


def test_facet_grid_drop_false():
    data = mpg.copy()
    data["drv"] = pd.Categorical(data["drv"], ["4", "f", "r", "Q"])

    p = (
        ggplot(data, aes(x="displ", y="hwy"))
        + geom_point()
        + facet_grid("drv", drop=False)
    )
    assert p == "facet_grid_drop_false"


def test_facet_grid_space_free():
    p = (
        ggplot(mtcars, aes("wt", "mpg"))
        + geom_point()
        + facet_grid("am", "vs", space="free", scales="free")
    )
    assert p == "facet_grid_space_free"


def test_facet_grid_space_ratios():
    p = (
        ggplot(mtcars, aes("wt", "mpg"))
        + geom_point()
        + facet_grid("am", "vs", space={"y": [1, 2], "x": [1, 2]})
    )
    assert p == "facet_grid_space_ratios"


# Edge cases


def test_non_mapped_facetting():
    p = g + geom_abline(intercept=0, slope=1, size=1) + facet_wrap("var1")
    assert p == "non_mapped_facetting"


def test_dir_v_ncol():
    p = (
        ggplot(mpg)
        + aes(x="displ", y="hwy")
        + facet_wrap("class", dir="v", ncol=4, as_table=False)
        + geom_point()
    )
    assert p == "dir_v_ncol"


def test_variable_and_annotate():
    p = (
        g
        + annotate("point", x=4.5, y=5.5, color="cyan", size=10)
        + facet_wrap("g")
    )
    assert p == "variable_and_annotate"


def test_manual_mapping_with_lists():
    p = (
        g
        + annotate(
            "abline", intercept=[4, 10], slope=[-1, -1], color=["red", "blue"]
        )
        + facet_wrap("var1")
    )
    assert p == "manual_mapping_with_lists"


def test_array_mapping_and_evaluation():
    # GH548
    # When we map to array/series of values, the aes evaluation
    # should not mix up the values.
    data = pd.DataFrame(
        {"x": range(12), "y": range(12), "g": list("abcd") * 3}
    )

    # should be the same as if color="g"
    p = (
        ggplot(data, aes("x", "y", color=data["g"]))
        + geom_point(size=4)
        + geom_path()
        + facet_wrap("g")
    )
    assert p == "array_mapping_and_evaluation"


def test_facetting_with_unused_categories():
    data = pd.DataFrame(
        {
            "row": ["a", "a", "b", "b"],
            "col": pd.Categorical(
                ["u", "v", "u", "v"],
                # Edge case was triggered when the unsed category
                # was listed before a used category i.e. x before v
                categories=["u", "x", "v"],
            ),
            "x": 1,
            "y": 1,
        }
    )

    p = ggplot(data, aes("x", "y")) + geom_point() + facet_grid("row", "col")

    # No exception
    p.draw_test()  # pyright: ignore


@pytest.mark.pandas_only
@pytest.mark.parametrize(
    "key",
    [
        pd.Series(["a", pd.NA, "b"], dtype="string"),
        pd.Series([False, pd.NA, True], dtype="boolean"),
    ],
    ids=["string", "boolean"],
)
def test_nullable_facet_and_colour(key: pd.Series) -> None:
    df = pd.DataFrame({"x": [1, 2, 3], "g": key})
    p = ggplot(df, aes("x", "x", color="g")) + geom_point() + facet_wrap("g")
    built = p.build()
    data = built.layers[0].data.sort("x")
    assert data["group"].to_list() == [1, 3, 2]
    assert data["PANEL"].to_list() == [1, 3, 2]
    scale = built.scales.get_scales("color")
    assert scale is not None
    colours = data["color"].to_list()
    assert colours[1] == scale.na_value
    assert len(set(colours)) == 3


@pytest.mark.pandas_only
def test_nullable_facet_with_unused_levels() -> None:
    df = pd.DataFrame(
        {
            "x": [1, 2, 3],
            "g": pd.Series([1, pd.NA, 2], dtype="Int64"),
            "cat": pd.Categorical(["a"] * 3, categories=["a", "b"]),
        }
    )
    p = (
        ggplot(df, aes("x", "x"))
        + geom_point()
        + facet_wrap(["g", "cat"], drop=False)
    )
    built = p.build()
    layout = built.layout.layout
    assert layout["g"].to_list() == [1, 1, 2, 2, pd.NA, pd.NA]
    assert layout["cat"].to_list() == ["a", "b"] * 3
    assert built.layers[0].data.sort("x")["PANEL"].to_list() == [1, 5, 3]


def test_facet_grid_with_missing_categorical_values():
    data = pd.DataFrame(
        {
            "x": [0.0] * 6,
            "y": [0.0] * 6,
            "row": ["a", "a", "a", "b", "b", "b"],
            "col": pd.Categorical(
                ["x", "y", None, "x", "y", None],
                categories=["x", "y"],
            ),
        }
    )

    p = ggplot(data, aes("x", "y")) + geom_point() + facet_grid("row", "col")

    # No exception
    p.draw_test()  # pyright: ignore


def test_invalid_scales_value_raises():
    with pytest.raises(ValueError):
        # note the missing underscore
        facet_wrap("var1", scales="freey")
    # none of these raise
    facet_wrap("var1", scales="fixed")
    facet_wrap("var1", scales="free")
    facet_wrap("var1", scales="free_x")
    facet_wrap("var1", scales="free_y")


def test_mixed_backend_nullable_facet_keys() -> None:
    import polars as pl

    k = 2**53 + 1
    first = pl.DataFrame({"x": [0, 1], "y": [0, 1], "g": [k, k + 1]})
    second = pd.DataFrame(
        {"x": [2, 3], "y": [2, 3], "g": pd.Series([k, None], dtype="Int64")}
    )
    p = (
        ggplot(first, aes("x", "y"))
        + geom_point()
        + geom_point(data=second)
        + facet_wrap("g")
    )
    p.draw_test()  # pyright: ignore[reportAttributeAccessIssue]
    assert p.built.layout.layout["g"].to_list() == [k, k + 1, None]
    assert p.built.layers[0].data["PANEL"].to_list() == [1, 2]
    assert p.built.layers[1].data["PANEL"].to_list() == [1, 3]


@pytest.mark.parametrize("axis", ["rows", "cols"])
def test_grid_margins_follow_facet_order(axis: str) -> None:
    points = pd.DataFrame({"a": ["A", "A"], "b": ["u", "v"], "x": [1, 2]})
    facets = (
        facet_grid(rows=["a", "b"], margins=True)
        if axis == "rows"
        else facet_grid(cols=["a", "b"], margins=True)
    )
    for columns in (["a", "b", "x"], ["b", "a", "x"]):
        p = (
            ggplot(points[columns], aes("x", "x"))
            + geom_point()
            + geom_point(data=points[["a", "x"]])
            + facets
        )
        p.draw_test()  # pyright: ignore[reportAttributeAccessIssue]
        assert p.built.layout.layout.select("a", "b").rows() == [
            ("A", "u"),
            ("A", "v"),
            ("A", "(all)"),
            ("(all)", "(all)"),
        ]
        assert p.built.layers[0].data["PANEL"].to_list() == [1, 2, 3, 3, 4, 4]
        assert p.built.layers[1].data["PANEL"].to_list() == [
            1,
            1,
            2,
            2,
            3,
            3,
            4,
            4,
        ]


def test_categorical_facet_named_df() -> None:
    points = pd.DataFrame(
        {"x": [1, 2, 3], "df": pd.Categorical(["a", "b", "a"])}
    )
    p = ggplot(points, aes("x", "x")) + geom_point() + facet_wrap("df")
    p.draw_test()  # pyright: ignore[reportAttributeAccessIssue]
    assert p.built.layout.layout["df"].to_list() == ["a", "b"]
