import narwhals as nw
import numpy as np
import pandas as pd

from plotnine import aes, geom_bin_2d, ggplot, scale_x_log10

n = 20  # Make even for best results
reps = np.hstack(
    [np.arange(int(np.ceil(n / 2))), np.arange(int(np.ceil(n // 2)))[::-1]]
)
diagonal = np.repeat(np.arange(n), reps)

data = pd.DataFrame(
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
    data = pd.DataFrame({"x": [1, 10, 100, 1000], "y": range(4)})
    p = ggplot(data, aes("x", "y")) + geom_bin_2d(
        breaks=([5, 50, 500], [0.5, 1.5, 2.5])
    )
    out1 = nw.from_native(p.layer_data())
    out2 = nw.from_native((p + scale_x_log10()).layer_data())
    np.testing.assert_allclose(out1["xmax"], [50, 500])
    np.testing.assert_allclose(out2["xmax"], np.log10([50, 500]))


def test_unequal_breaks_across_groups() -> None:
    data = pd.DataFrame(
        {"x": [1, -1, 1], "y": [0.5] * 3, "g": ["a", "b", "b"]}
    )
    p = ggplot(data, aes("x", "y", group="g")) + geom_bin_2d(
        breaks=([0, 2, 10], [0, 1])
    )
    out = nw.from_native(p.layer_data())
    np.testing.assert_array_equal(out["xmin"], [0, 0])
    np.testing.assert_array_equal(out["xmax"], [2, 2])
    np.testing.assert_array_equal(out["count"], [1, 1])


def test_single_bin() -> None:
    data = pd.DataFrame({"x": [0.5], "y": [0.5]})
    p = ggplot(data, aes("x", "y")) + geom_bin_2d(breaks=[0, 1])
    out = nw.from_native(p.layer_data())
    assert out.select("xmin", "xmax", "ymin", "ymax").rows() == [(0, 1, 0, 1)]
