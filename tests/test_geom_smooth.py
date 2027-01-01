import sys

import narwhals as nw
import numpy as np
import pandas as pd
import pytest
import statsmodels.api as sm

from plotnine import (
    aes,
    after_stat,
    coord_trans,
    facet_wrap,
    geom_point,
    geom_smooth,
    ggplot,
    stat_smooth,
)
from plotnine.exceptions import PlotnineWarning

from .data import DataFrame

random_state = np.random.RandomState(1234567890)
n = 100

# linear relationship
x = np.linspace(0, 1, n)
y = 4 * x + 5
y_noisy = y + 0.1 * random_state.randn(n)
linear_data = DataFrame({"x": x, "y": y, "y_noisy": y_noisy})


# non-linear relationship
x = np.linspace(-2 * np.pi, 2 * np.pi, n)
y = np.sin(x)
y_noisy = y + 0.1 * random_state.randn(n)
non_linear_data = DataFrame({"x": x, "y": y, "y_noisy": y_noisy})

# discrete_x
discrete_data_x = DataFrame(
    {"x": range(10), "y": [1, 2, 3, 4, 4, 5, 6, 7, 8, 9]}
)

# continuous_x
continuous_data_x = DataFrame({"x": np.arange(1, 21) + 0.2, "y": range(1, 21)})

# linear relationship, values greater than zero
n = 10
x = np.arange(1, 1 + n)
y = x + 11
y_noisy = y + random_state.rand(n)
linear_data_gtz = DataFrame({"x": x, "y": y, "y_noisy": y_noisy})


@pytest.mark.parametrize("se", [False, True])
@pytest.mark.parametrize("local", ["loess", "lowess"])
@pytest.mark.parametrize("largest", [1999, 2000])
def test_auto_method(
    largest: int, local: str, se: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    if local == "lowess":
        monkeypatch.setitem(sys.modules, "skmisc.loess", None)

    x = np.linspace(0, 6, largest + 150)
    data = DataFrame(
        {"x": x, "y": np.sin(x), "g": np.arange(len(x)) < largest}
    )
    plot = ggplot(data, aes("x", "y", group="g")) + geom_smooth(se=se)
    expected = local if largest == 1999 else "glm"
    if expected == "lowess" and se:
        with pytest.warns(PlotnineWarning, match="Confidence intervals"):
            layer = plot.build().layers[0]
    else:
        layer = plot.build().layers[0]
    assert layer.stat.params["method"] == expected


def test_linear_smooth():
    p = (
        ggplot(linear_data, aes("x"))
        + geom_point(aes(y="y_noisy"))
        + geom_smooth(aes(y="y_noisy"), method="lm", span=0.3, color="blue")
    )

    assert p == "linear_smooth"


def test_linear_smooth_no_ci():
    p = (
        ggplot(linear_data, aes("x"))
        + geom_point(aes(y="y_noisy"))
        + geom_smooth(
            aes(y="y_noisy"), method="lm", span=0.3, color="blue", se=False
        )
    )

    assert p == "linear_smooth_no_ci"


def test_non_linear_smooth():
    p = (
        ggplot(linear_data, aes("x"))
        + geom_point(aes(y="y_noisy"))
        + geom_smooth(aes(y="y_noisy"), method="loess", span=0.3, color="blue")
    )

    assert p == "non_linear_smooth"


def test_non_linear_smooth_no_ci():
    p = (
        ggplot(linear_data, aes("x"))
        + geom_point(aes(y="y_noisy"))
        + geom_smooth(
            aes(y="y_noisy"), method="loess", span=0.3, color="blue", se=False
        )
    )

    assert p == "non_linear_smooth_no_ci"


def test_discrete_x():
    p = (
        ggplot(discrete_data_x, aes("x", "y"))
        + geom_point()
        + geom_smooth(color="blue")
    )

    assert p == "discrete_x"


def test_discrete_x_fullrange():
    p = (
        ggplot(discrete_data_x, aes("x", "y"))
        + geom_point()
        + geom_smooth(color="blue", fullrange=True)
    )

    assert p == "discrete_x_fullrange"


def test_continuous_x():
    n = len(continuous_data_x)
    p = (
        ggplot(continuous_data_x, aes("x", "y"))
        + geom_point()
        + geom_smooth(
            continuous_data_x[3 : n - 3],
            method="loess",
            color="blue",
            fullrange=False,
        )
    )
    assert p == "continuous_x"


def test_continuous_x_fullrange():
    n = len(continuous_data_x)
    p = (
        ggplot(continuous_data_x, aes("x", "y"))
        + geom_point()
        + geom_smooth(
            continuous_data_x[3 : n - 3],
            method="loess",
            color="blue",
            fullrange=True,
            method_args={"surface": "direct"},
        )
    )

    assert p == "continuous_x_fullrange"


def test_coord_trans_se_false():
    # scatter plot with LM fit using log-log coordinates
    p = (
        ggplot(linear_data_gtz, aes(x="x", y="y_noisy"))
        + geom_point()
        + coord_trans(x="log10", y="log10")
        + geom_smooth(method="lm", se=False)
    )
    assert p == "coord_trans_se_false"


class TestOther:
    p = ggplot(linear_data, aes("x")) + geom_point(aes(y="y_noisy"))

    def test_wls(self):
        p = self.p + geom_smooth(aes(y="y_noisy"), method="wls")
        p.draw_test()

    def test_rlm(self):
        p = self.p + geom_smooth(aes(y="y_noisy"), method="rlm")
        with pytest.warns(PlotnineWarning):
            p.draw_test()

    def test_glm(self):
        p = self.p + geom_smooth(
            aes(y="y_noisy"), method="glm", method_args={"family": "gaussian"}
        )
        p.draw_test()

    def test_gls(self):
        p = self.p + geom_smooth(aes(y="y_noisy"), method="gls")
        p.draw_test()

    def test_lowess(self):
        p = self.p + geom_smooth(aes(y="y_noisy"), method="lowess")
        with pytest.warns(PlotnineWarning):
            p.draw_test()

    def test_mavg(self):
        p = self.p + geom_smooth(
            aes(y="y_noisy"), method="mavg", method_args={"window": 10}
        )
        p.draw_test()

    def test_gpr(self):
        try:
            from sklearn import gaussian_process  # noqa: F401
        except ImportError:
            return

        p = self.p + geom_smooth(aes(y="y_noisy"), method="gpr")
        with pytest.warns(UserWarning):
            p.draw_test()


@pytest.mark.parametrize(
    "kwargs",
    [{}, {"formula": "y ~ x"}, {"method_args": {"family": "gaussian"}}],
)
def test_glm_prediction_se(kwargs: dict) -> None:
    data = DataFrame({"x": [1, 2, 3, 4, 5], "y": [1, 3, 2, 5, 4]})
    p = ggplot(data, aes("x", "y"))
    smooth = geom_smooth(aes(color=after_stat("se")), method="glm", **kwargs)
    out = nw.from_native((p + smooth).layer_data())

    # The fitted line is y = 0.6 + 0.8x with residual variance 1.2.
    se = np.sqrt(1.2 * (1 / 5 + (out["x"].to_numpy() - 3) ** 2 / 10))
    np.testing.assert_allclose(out["se"], se)
    assert out["color"].n_unique() > 1

    fit = p + geom_smooth(method="glm", se=False, **kwargs)
    assert {"se", "ymin", "ymax"}.isdisjoint(fit.layer_data().columns)


@pytest.mark.parametrize("pyarrow", [False, True])
@pytest.mark.parametrize("se", [False, True])
def test_mavg_large_offset(pyarrow: bool, se: bool) -> None:
    x = np.arange(7)
    offset = 1e10
    values = {"x": x, "y": offset + x}
    if pyarrow:
        df = pytest.importorskip("pyarrow").table(values)
    else:
        df = DataFrame(values)
    p = ggplot(df, aes("x", "y")) + geom_smooth(
        method="mavg", method_args={"window": 3}, se=se
    )
    out = nw.from_native(p.layer_data())

    np.testing.assert_array_equal(out["x"], x[3:])
    means = np.arange(2, 6)
    np.testing.assert_allclose(out["y"] - offset, means, atol=2e-6, rtol=0)
    if not se:
        assert {"se", "ymin", "ymax"}.isdisjoint(out.columns)
        return

    np.testing.assert_allclose(out["se"], 1)
    # The 95% interval uses four degrees of freedom.
    for column, delta in (("ymin", -2.776445), ("ymax", 2.776445)):
        np.testing.assert_allclose(
            out[column] - offset, means + delta, atol=2e-6, rtol=0
        )


def test_mavg_step() -> None:
    x = np.arange(12)
    p = ggplot(DataFrame({"x": x, "y": x**2}), aes("x", "y"))
    full = p + geom_smooth(method="mavg", method_args={"window": 3})
    stepped = p + geom_smooth(
        method="mavg", method_args={"window": 3, "step": 2}
    )
    expected = nw.from_native(full.layer_data())
    actual = nw.from_native(stepped.layer_data())

    np.testing.assert_array_equal(actual["x"], [6, 8, 10])
    for column in ("y", "se", "ymin", "ymax"):
        np.testing.assert_allclose(actual[column], expected[column][3::2])


def test_mavg_intervals_across_batches() -> None:
    from scipy.stats import t

    # Two full batches and a partial one. Each window has a distinct spread.
    window = 512
    x = np.arange(1600)
    y = x**2
    p = ggplot(DataFrame({"x": x, "y": y}), aes("x", "y")) + geom_smooth(
        method="mavg", method_args={"window": window}, se=True
    )
    out = nw.from_native(p.layer_data())

    ends = x[window:]
    samples = [y[i - window + 1 : i + 1] for i in ends]
    means = np.array([s.mean() for s in samples])
    se = np.array([s.std(ddof=1) for s in samples])
    lower, upper = t.interval(0.95, df=len(ends), loc=means, scale=se)
    np.testing.assert_array_equal(out["x"], ends)
    np.testing.assert_allclose(out["y"], means)
    np.testing.assert_allclose(out["se"], se)
    np.testing.assert_allclose(out["ymin"], lower)
    np.testing.assert_allclose(out["ymax"], upper)


def test_sorts_by_x():
    data = DataFrame({"x": [5, 0, 1, 2, 3, 4], "y": range(6)})
    p = ggplot(data, aes("x", "y")) + geom_smooth(stat="identity")

    assert p == "sorts_by_x"


def test_legend_fill_ratio():
    p = (
        ggplot(linear_data, aes("x", color="x<0.5"))
        + geom_point(aes(y="y_noisy"))
        + geom_smooth(aes(y="y_noisy"), method="lm", size=0.5, span=0.3)
    )

    assert p == "legend_fill_ratio"


def test_init_and_fit_kwargs():
    data = DataFrame(
        {
            "x": np.arange(11),
            "y": [0.0, 0, 0, 0.05, 0.25, 0.5, 0.75, 0.95, 1, 1, 1],
        }
    )

    p = (
        ggplot(data, aes("x", "y"))
        + geom_point()
        + geom_smooth(
            method="glm",
            method_args={
                "family": sm.families.Binomial(),  # init parameter
                "method": "minimize",  # fit parameter
            },
            se=False,
        )
    )

    assert p == "init_and_fit_kwargs"


n = 100
random_state = np.random.RandomState(123)
mu = 0
sigma = 0.065
noise = random_state.randn(n) * sigma + mu
x = np.linspace(-2 * np.pi, 2 * np.pi, n)
data = DataFrame(
    {
        "x": x,
        "y": np.sin(x) + noise,
    }
)


@pytest.mark.filterwarnings(
    "error:Using dict data structures with formula:DeprecationWarning"
)
@pytest.mark.filterwarnings(
    "error:EvalEnvironment is deprecated:FutureWarning"
)
class TestFormula:
    p = ggplot(data, aes("x", "y")) + geom_point()

    def test_lm(self) -> None:
        def sine(x: pd.Series) -> np.ndarray:
            return np.sin(np.asarray(x))

        p = ggplot(data, aes("x", "y")) + geom_point()
        p += stat_smooth(
            method="lm", formula="y ~ sine(x)", fill="red", se=True
        )
        assert p == "lm_formula"

    def test_lm_weights(self):
        p = (
            self.p
            + aes(weight="x.abs()")
            + stat_smooth(
                method="lm", formula="y ~ np.sin(x)", fill="red", se=True
            )
        )
        assert p == "lm_formula_weights"

    def test_glm(self):
        p = self.p + stat_smooth(
            method="glm", formula="y ~ np.sin(x)", fill="red", se=True
        )
        assert p == "glm_formula"

    def test_rlm(self):
        p = self.p + stat_smooth(
            method="rlm", formula="y ~ np.sin(x)", fill="red", se=False
        )

        assert p == "rlm_formula"

    def test_gls(self):
        p = self.p + stat_smooth(
            method="gls", formula="y ~ np.sin(x)", fill="red", se=True
        )
        assert p == "gls_formula"


def test_auto_method_counts_groups_within_panels() -> None:
    x = np.linspace(0, 1, 1100)
    panels = DataFrame(
        {
            "x": np.tile(x, 2),
            "y": np.tile(x**2, 2),
            "f": np.repeat([0, 1], len(x)),
        }
    )
    p = ggplot(panels, aes("x", "y")) + facet_wrap("f") + stat_smooth(se=False)

    assert p.build().layers[0].stat.params["method"] == "loess"


@pytest.mark.parametrize("options", [{}, {"center": True}])
@pytest.mark.parametrize("window", [-2, 1.5, True])
def test_invalid_mavg_window(window: float, options: dict) -> None:
    p = ggplot(linear_data, aes("x", "y")) + geom_smooth(
        method="mavg", method_args={"window": window, **options}, se=False
    )
    with pytest.raises(
        ValueError, match="window must be a non-negative integer"
    ):
        p.build()


def test_auto_method_excludes_censored_pairs() -> None:
    from plotnine import ylim

    x = np.arange(2000, dtype=float)
    y = np.sin(x / 300)
    y[-1] = 5
    data = DataFrame({"x": x, "y": y})
    p = ggplot(data, aes("x", "y")) + geom_smooth(se=False)
    censored = (p + ylim(-2, 2)).layer_data()
    trimmed = (
        ggplot(data[:-1], aes("x", "y")) + geom_smooth(se=False)
    ).layer_data()
    np.testing.assert_allclose(censored["y"], trimmed["y"])
    assert len((p + ylim(6, 7)).layer_data()) == 0
