import numpy as np

from plotnine import aes, coord_flip, geom_sina, geom_violin, ggplot, labs

from .data import DataFrame

n = 50
random_state = np.random.RandomState(123)
uni = random_state.normal(5, 0.25, n)
bi = np.hstack(
    [random_state.normal(4, 0.25, n), random_state.normal(6, 0.25, n)]
)
tri = np.hstack(
    [
        random_state.normal(4, 0.125, n),
        random_state.normal(5, 0.125, n),
        random_state.normal(6, 0.125, n),
    ]
)

cats = ["uni", "bi", "tri"]

data = DataFrame(
    {
        "dist": np.repeat(cats, [len(uni), len(bi), len(tri)]),
        "value": np.hstack([uni, bi, tri]),
    }
)

base = ggplot(data, aes("factor(dist, categories=cats)", "value")) + labs(
    x="dist"
)


def test_scale_area():
    p = (
        base
        + geom_violin(scale="area")
        + geom_sina(scale="area", random_state=123)
    )

    assert p == "scale_area"


def test_scale_count():
    p = (
        base
        + geom_violin(scale="count")
        + geom_sina(scale="count", random_state=123)
    )

    assert p == "scale_count"


def test_scale_area_coordatalip():
    p = (
        base
        + geom_violin(scale="area")
        + geom_sina(scale="area", random_state=123)
        + coord_flip()
    )

    assert p == "scale_area+coord_flip"


def test_method_counts():
    p = base + geom_violin() + geom_sina(method="counts", random_state=123)

    assert p == "method_counts"


def test_style():
    p = (
        base
        + geom_violin(style="left-right")
        + geom_sina(style="left-right", random_state=123)
    )

    assert p == "style"
