import numpy as np
import pytest

from plotnine.scales import scale_x_continuous, scale_x_discrete
from plotnine.stats.binning import (
    _adjust_breaks,
    breaks_from_bins,
    breaks_from_binwidth,
    fuzzybreaks,
)


def test_breaks_from_bins():
    n = 10
    x = list(range(n))
    limits = min(x), max(x)
    breaks = breaks_from_bins(limits, n)
    breaks2 = breaks_from_bins(limits, n, center=limits[0])

    # correct no. of breaks
    assert len(breaks) - 1 == n
    # breaks include the limits
    assert min(breaks) <= limits[0]
    assert max(breaks) >= limits[1]
    # limits are at mid-points of the bins in which they fall
    assert (breaks[1] + breaks[0]) / 2 == limits[0]
    assert (breaks[-1] + breaks[-2]) / 2 == limits[1]
    assert list(breaks) == list(breaks2)

    breaks = breaks_from_bins(limits, n, boundary=limits[0])
    assert list(breaks) == x


def test_breaks_from_binwidth():
    n = 10
    x = list(range(n))
    limits = min(x), max(x)
    breaks = breaks_from_binwidth(limits, binwidth=1)
    breaks2 = breaks_from_binwidth(limits, binwidth=1, center=limits[0])

    # correct no. of breaks
    assert len(breaks) - 1 == n
    # breaks include the limits
    assert min(breaks) <= limits[0]
    assert max(breaks) >= limits[1]
    # limits are at mid-points of the bins in which they fall
    assert (breaks[1] + breaks[0]) / 2 == limits[0]
    assert (breaks[-1] + breaks[-2]) / 2 == limits[1]
    assert list(breaks) == list(breaks2)


def test_fuzzybreaks():
    n = 10
    x = list(range(n))
    limits = min(x), max(x)
    # continuous scale
    cscale = scale_x_continuous(limits=limits)
    cscale.train(x)

    breaks = fuzzybreaks(cscale, bins=n - 1, right=True)
    assert breaks[0] <= limits[0]
    assert breaks[-1] >= limits[1]
    assert all(_x < b for _x, b in zip(x[1:-1], breaks[1:-1]))

    breaks = fuzzybreaks(cscale, bins=n - 1, right=False)
    assert breaks[0] <= limits[0]
    assert breaks[-1] >= limits[1]
    assert all(b < _x for _x, b in zip(x[1:-1], breaks[1:-1]))

    breaks = fuzzybreaks(cscale, binwidth=1, right=True)
    assert breaks[0] <= limits[0]
    assert breaks[-1] >= limits[1]
    assert all(_x < b for _x, b in zip(x[1:-1], breaks[1:-1]))

    # discrete scale
    x = list(range(1, n + 1))  # items are "labelled" 1 to n
    dscale = scale_x_discrete(limits=x)
    breaks = fuzzybreaks(dscale)
    # The breaks create bins centered on the limits
    assert list((breaks[:-1] + breaks[1:]) / 2) == x


def test_adjust_breaks_right():
    def _test(a, b):
        assert b[0] <= a[0]
        assert all(a[1:] <= b[1:])

    # All positive
    a = np.linspace(1, 2, 11)
    b = _adjust_breaks(a, right=True)
    _test(a, b)

    # zero on the Left
    a = np.linspace(0, 1, 11)
    b = _adjust_breaks(a, right=True)
    _test(a, b)

    # zero on the right
    a = np.linspace(-1, 0, 11)
    b = _adjust_breaks(a, right=True)
    _test(a, b)

    # All negative
    a = np.linspace(-2, -1, 11)
    b = _adjust_breaks(a, right=True)
    _test(a, b)


def test_adjust_breaks_right_False():
    def _test(a, b):
        assert a[-1] <= b[-1]
        assert all(b[:-1] <= a[:-1])

    # All positive
    a = np.linspace(1, 2, 11)
    b = _adjust_breaks(a, right=False)
    _test(a, b)

    # zero on the Left
    a = np.linspace(0, 1, 11)
    b = _adjust_breaks(a, right=False)
    _test(a, b)

    # zero on the right
    a = np.linspace(-1, 0, 11)
    b = _adjust_breaks(a, right=False)
    _test(a, b)

    # All negative
    a = np.linspace(-2, -1, 11)
    b = _adjust_breaks(a, right=False)
    _test(a, b)


@pytest.mark.parametrize("right", [True, False])
@pytest.mark.parametrize("include_lowest", [True, False])
def test_cut_matches_pandas(right, include_lowest):
    import pandas as pd

    from plotnine.stats.binning import cut

    rng = np.random.default_rng(123)
    x = np.hstack([rng.uniform(-1, 11, 500), [0, 10, 5, np.nan]])
    bins = np.linspace(0, 10, 11)
    result = cut(x, bins, right=right, include_lowest=include_lowest)
    expected = pd.cut(
        x, bins, right=right, include_lowest=include_lowest, labels=False
    )
    np.testing.assert_array_equal(result, expected)


def test_discrete_bins_ignore_tick_selection() -> None:
    import pandas as pd

    from plotnine import aes, ggplot, stat_bin_2d, stat_summary_bin

    data = pd.DataFrame({"x": ["a", "b", "c"], "y": [1, 2, 3]})
    for ticks in (["a"], []):
        p = ggplot(data, aes("x", "y")) + scale_x_discrete(breaks=ticks)
        cells = (p + stat_bin_2d(bins=2)).layer_data()
        summaries = (
            p + stat_summary_bin(fun_y=np.mean, geom="point")
        ).layer_data()
        assert list(cells["count"]) == [1, 1, 1]
        assert list(summaries["y"]) == [1, 2, 3]


def test_constant_coordinate_bins() -> None:
    import pandas as pd

    from plotnine import aes, ggplot, stat_bin_2d, stat_summary_bin

    data = pd.DataFrame({"x": [1, 1, 1], "y": [1, 2, 3]})
    p = ggplot(data, aes("x", "y"))
    summary = (p + stat_summary_bin(fun_data="mean_se")).layer_data()
    assert list(summary["x"]) == [1]
    assert list(summary["y"]) == [2]
    for axis, mapping in (("x", aes("x", "y")), ("y", aes("y", "x"))):
        out = (p + stat_bin_2d(mapping)).layer_data()
        assert sum(out["count"]) == 3
        assert all(out[f"{axis}min"] < 1)
        assert all(out[f"{axis}max"] > 1)


@pytest.mark.parametrize("dtype", ["int64", "uint64"])
def test_large_integer_bins(dtype: str) -> None:
    import pandas as pd

    from plotnine import aes, ggplot, stat_bin_2d, stat_summary_bin

    b = 2**53
    edges = [b - 2, b, b + 2]
    data = pd.DataFrame(
        {"x": np.array([b, b + 1], dtype=dtype), "y": [0.25, 0.75]}
    )
    p = ggplot(data, aes("x", "y"))
    cells = (p + stat_bin_2d(breaks=(edges, [0, 1]), drop=False)).layer_data()
    assert list(cells["count"]) == [1, 1]
    summary = p + stat_summary_bin(breaks=edges, fun_y=np.mean, geom="point")
    assert list(summary.layer_data()["y"]) == [0.25, 0.75]
