import numpy as np
import pytest

from plotnine import aes, geom_point, geom_quantile, ggplot

from .data import DataFrame

n = 200  # Should not be too big, affects the test duration
random_state = np.random.RandomState(1234567890)
# points that diverge like a point flash-light
data = DataFrame(
    {"x": np.arange(n), "y": np.arange(n) * (1 + random_state.rand(n))}
)


@pytest.mark.filterwarnings(
    "error:Using dict data structures with formula:DeprecationWarning"
)
@pytest.mark.filterwarnings(
    "error:EvalEnvironment is deprecated:FutureWarning"
)
def test_lines() -> None:
    p = (
        ggplot(data, aes(x="x", y="y"))
        + geom_point(alpha=0.5)
        + geom_quantile(quantiles=[0.001, 0.5, 0.999], formula="y~x", size=2)
    )

    absolute = np.absolute  # noqa: F841 - Used in the formula
    p2 = (
        ggplot(data, aes(x="x", y="y"))
        + geom_point(alpha=0.5)
        + geom_quantile(
            quantiles=[0.001, 0.5, 0.999], formula="y ~ absolute(x)", size=2
        )
    )

    # Two (.001, .999) quantile lines should bound the points
    # from below and from above, and the .5 line should go
    # through middle (approximately).
    assert p == "lines"
    assert p2 == "lines"
