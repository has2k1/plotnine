import numpy as np
import pandas as pd
import pytest

from plotnine import aes, geom_point, ggplot, stat_summary

random_state = np.random.RandomState(1234567890)

data = pd.DataFrame(
    {
        "x": list("aaaaabbbbcccccc"),
        "y": [1, 2, 3, 4, 5, 1.5, 1.5, 6, 6, 5, 5, 5, 5, 5, 5],
    }
)


@pytest.mark.parametrize(
    "generator", [np.random.RandomState, np.random.default_rng]
)
def test_bootstrap_batches_preserve_samples(generator):
    from plotnine.stats.stat_summary import bootstrap_statistics

    series = pd.Series(np.arange(2001, dtype=float))
    rng = generator(42)
    reference = generator(42)
    draw = getattr(reference, "integers", None) or reference.randint
    indices = draw(0, len(series), size=(513, len(series)))
    means = np.sort(series.to_numpy()[indices].mean(axis=1))
    sizes = []

    def mean(x, axis=None):
        if axis is not None:
            sizes.append(len(x))
        return np.mean(x, axis=axis)

    result = bootstrap_statistics(series, mean, 513, 0.9, rng)
    assert result.iloc[0].tolist() == [means[25], means[487], series.mean()]
    assert rng.random() == reference.random()
    assert sum(sizes) == 513 and len(sizes) > 1


def test_mean_cl_boot():
    p = ggplot(data, aes("x", "y")) + stat_summary(
        fun_data="mean_cl_boot", random_state=random_state, size=2
    )

    assert p == "mean_cl_boot"


def test_mean_cl_normal():
    p = ggplot(data, aes("x", "y")) + stat_summary(
        fun_data="mean_cl_normal", size=2
    )

    assert p == "mean_cl_normal"


def test_mean_sdl():
    p = ggplot(data, aes("x", "y")) + stat_summary(fun_data="mean_sdl", size=2)

    assert p == "mean_sdl"


def test_median_hilow():
    p = ggplot(data, aes("x", "y")) + stat_summary(
        fun_data="median_hilow", size=2
    )

    assert p == "median_hilow"


def test_mean_se():
    p = ggplot(data, aes("x", "y")) + stat_summary(fun_data="mean_se", size=2)

    assert p == "mean_se"


def test_funargs():
    p = (
        ggplot(data, aes("x", "y"))
        + stat_summary(fun_data="mean_cl_normal", size=2, color="blue")
        + stat_summary(
            fun_data="mean_cl_normal",
            fun_args={"confidence_interval": 0.5},
            size=2,
            color="green",
        )
    )

    assert p == "fun_args"


def test_summary_functions():
    p = ggplot(data, aes("x", "y")) + stat_summary(
        fun_y=np.mean, fun_ymin=np.min, fun_ymax=np.max, size=2
    )

    assert p == "summary_functions"


def test_stat_summary_raises_on_invalid_parameters():
    with pytest.raises(TypeError):
        geom_point(stat_summary(funy=np.mean))
    with pytest.raises(TypeError):
        geom_point(stat_summary(does_not_exist=1))
