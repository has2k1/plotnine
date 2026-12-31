from plotnine import aes, geom_crossbar, ggplot

from .data import DataFrame

n = 4
data = DataFrame(
    {
        "x": [1] * n,
        "ymin": range(1, 2 * n + 1, 2),
        "y": [i + 0.1 + i / 10 for i in range(1, 2 * n + 1, 2)],
        "ymax": range(2, 2 * n + 2, 2),
        "z": range(n),
    }
)


def test_aesthetics():
    p = (
        ggplot(data, aes(y="y", ymin="ymin", ymax="ymax"))
        + geom_crossbar(aes("x"), size=2)
        + geom_crossbar(aes("x+1", alpha="z"), fill="green", width=0.2, size=2)
        + geom_crossbar(aes("x+2", linetype="factor(z)"), size=2)
        + geom_crossbar(aes("x+3", color="factor(z)"), size=2)
        + geom_crossbar(aes("x+4", size="z"))
    )

    assert p == "aesthetics"


def test_zero_width():
    df = DataFrame({"x": [1, 2], "y": [1, 2]})
    p = ggplot(df, aes("x", "y", ymin="y-1", ymax="y+1")) + geom_crossbar(
        width=0
    )
    data = p.layer_data()
    assert list(data["xmin"]) == list(data["xmax"])
