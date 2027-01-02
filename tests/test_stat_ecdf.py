import numpy as np
import pytest

from plotnine import aes, after_stat, ggplot, stat_ecdf

from .data import DataFrame

data = DataFrame({"x": range(10)})
p = ggplot(data, aes("x")) + stat_ecdf(size=2)


def test_ecdf():
    p = ggplot(data, aes("x")) + stat_ecdf(size=2)

    assert p == "ecdf"


def test_ecdf_no_pad():
    p = ggplot(data, aes("x")) + stat_ecdf(size=2, pad=False)

    assert p == "ecdf_no_pad"


@pytest.mark.parametrize(
    "values",
    [
        np.array([2**53, 2**53 + 1, 2**53 + 2], dtype=np.int64),
        np.array([2**63, 2**63 + 1, 2**63 + 1], dtype=np.uint64),
        np.array([-(2**53) - 1, -(2**53), -(2**53)], dtype=np.int64),
    ],
)
def test_ecdf_padding_preserves_integer_ranks(values):
    plot = ggplot(DataFrame({"x": values}), aes("x"))
    padded = (plot + stat_ecdf()).layer_data()
    unpadded = (plot + stat_ecdf(pad=False)).layer_data()
    expected = [
        np.count_nonzero(values <= x) / len(values) for x in np.unique(values)
    ]
    np.testing.assert_allclose(unpadded["ecdf"], expected)
    np.testing.assert_allclose(padded["ecdf"], [0, *expected, 1])
    assert np.isneginf(padded["x"][0])
    assert np.isposinf(padded["x"][len(expected) + 1])


def test_computed_y_column():
    p = (
        ggplot(data, aes("x"))
        + stat_ecdf(size=2)
        # Should be able to use calculated & create a new column called y
        + stat_ecdf(aes(y=after_stat("ecdf-0.2")), size=2, color="blue")
    )
    assert p == "computed_y_column"
