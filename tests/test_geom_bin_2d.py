import narwhals as nw
import numpy as np
import pytest

from plotnine import aes, geom_bin_2d, ggplot, scale_x_log10

from .data import DataFrame

n = 20  # Make even for best results
reps = np.hstack(
    [np.arange(int(np.ceil(n / 2))), np.arange(int(np.ceil(n // 2)))[::-1]]
)
diagonal = np.repeat(np.arange(n), reps)

data = DataFrame(
    {
        "x": np.hstack([diagonal, diagonal]),
        "y": np.hstack([diagonal, diagonal[::-1]]),
    }
)


def test_drop_true():
    p = ggplot(data, aes("x", "y")) + geom_bin_2d(binwidth=2, drop=True)
    assert p == "drop_true"


def test_drop_false():
    p = ggplot(data, aes("x", "y")) + geom_bin_2d(binwidth=2, drop=False)
    assert p == "drop_false"


def test_scale_transformed_breaks():
    data = DataFrame({"x": [1, 10, 100, 1000], "y": range(4)})
    p = ggplot(data, aes("x", "y")) + geom_bin_2d(
        breaks=([5, 50, 500], [0.5, 1.5, 2.5])
    )
    out1 = nw.from_native(p.layer_data())
    out2 = nw.from_native((p + scale_x_log10()).layer_data())
    np.testing.assert_allclose(out1["xmax"], [50, 500])
    np.testing.assert_allclose(out2["xmax"], np.log10([50, 500]))


def test_unequal_breaks_across_groups() -> None:
    data = DataFrame({"x": [1, -1, 1], "y": [0.5] * 3, "g": ["a", "b", "b"]})
    p = ggplot(data, aes("x", "y", group="g")) + geom_bin_2d(
        breaks=([0, 2, 10], [0, 1])
    )
    out = nw.from_native(p.layer_data())
    np.testing.assert_array_equal(out["xmin"], [0, 0])
    np.testing.assert_array_equal(out["xmax"], [2, 2])
    np.testing.assert_array_equal(out["count"], [1, 1])


@pytest.mark.parametrize(("x", "y"), [(0, 0.5), (0.5, 0), (0.5, 0.5), (1, 1)])
def test_single_bin(x: float, y: float) -> None:
    data = DataFrame({"x": [x], "y": [y]})
    p = ggplot(data, aes("x", "y")) + geom_bin_2d(breaks=[0, 1])
    out = nw.from_native(p.layer_data())
    assert out.select("xmin", "xmax", "ymin", "ymax").rows() == [(0, 1, 0, 1)]
    assert out["count"].to_list() == [1]


def test_drop_zero_weight_cells() -> None:
    data = DataFrame({"x": [0.5, 1.5], "w": [0, 1]})
    p = ggplot(data, aes("x", "x", weight="w"))
    breaks = [0, 1, 2]
    dropped = (p + geom_bin_2d(breaks=breaks, drop=True)).layer_data()
    kept = (p + geom_bin_2d(breaks=breaks, drop=False)).layer_data()
    assert list(dropped["count"]) == [1]
    assert list(kept["count"]) == [0, 0, 0, 1]


def test_density_per_unit_area() -> None:
    df = DataFrame({"x": [0.5, 2], "y": [0.5, 0.5], "w": [0, 0]})
    p = ggplot(df, aes("x", "y"))
    bins = geom_bin_2d(breaks=([0, 1, 3], [0, 1]), drop=False)
    out = (p + bins).layer_data()
    assert list(out["count"]) == [1, 1]
    assert list(out["density"]) == [0.5, 0.25]
    empty = (p + aes(weight="w") + bins).layer_data()
    assert list(empty["density"]) == [0, 0]


@pytest.mark.parametrize(
    "edges",
    [
        np.array([-100, 100], dtype=np.int8),
        np.array([-(2**63), 2**63 - 1], dtype=np.int64),
        np.array([2**53, 2**53 + 1], dtype=np.uint64),
    ],
)
@pytest.mark.parametrize("axis", ["x", "y"])
def test_density_with_integer_breaks(edges, axis) -> None:
    breaks = (edges, [0, 1]) if axis == "x" else ([0, 1], edges)
    df = DataFrame({"x": [int(breaks[0][0])], "y": [int(breaks[1][0])]})
    p = ggplot(df, aes("x", "y")) + geom_bin_2d(breaks=breaks)
    out = p.layer_data()
    width = int(edges[1]) - int(edges[0])
    assert list(out["count"]) == [1]
    assert list(out["density"]) == [1 / width]
