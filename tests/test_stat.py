import numpy as np
import pytest

from plotnine import aes, geom_bar, ggplot
from plotnine.exceptions import PlotnineError, PlotnineWarning
from plotnine.geoms.geom import geom
from plotnine.layer import layer
from plotnine.stats.stat import stat

from .data import DataFrame, mtcars


def test_stat_basics():
    class stat_abc(stat):
        DEFAULT_PARAMS = {"geom": "point", "position": "identity"}
        CREATES = {"fill"}

    class stat_efg(stat):
        DEFAULT_PARAMS = {"geom": "point", "position": "identity"}
        REQUIRED_AES = {"weight"}
        CREATES = {"fill"}

    p = ggplot(mtcars, aes(x="wt", y="mpg"))

    # stat_abc has no _calculate method
    with pytest.raises(NotImplementedError):
        (p + stat_abc()).show()

    # stat_efg requires 'weight' aesthetic
    with pytest.raises(PlotnineError):
        (p + stat_efg()).show()


def test_default_params_inheritance():
    class stat_abc(stat):
        DEFAULT_PARAMS = {"geom": "point", "param1": 1}

    dp = stat_abc.default_params
    assert dp["geom"] == "point"  # own declaration wins
    assert dp["param1"] == 1
    assert dp["position"] == "identity"  # from the base class
    assert dp["na_rm"] is False


def test_stat_parameter_sharing():
    # When the stat has a parameter with the same name as
    # the geom aesthetic,they both get their value

    # NOTE: This test may need to be modified when the
    # geom & stat internals change
    class stat_abc(stat):
        DEFAULT_PARAMS = {"geom": "point", "position": "identity", "weight": 1}
        REQUIRED_AES = {"x"}
        CREATES = {"y"}

        def compute_panel(self, data, scales):
            return data

    class geom_abc(geom):
        DEFAULT_PARAMS = {"stat": stat_abc, "position": "identity"}
        REQUIRED_AES = {"x", "weight"}

        @staticmethod
        def draw(pinfo, panel_params, coord, ax, **kwargs):
            pass

    # weight is manually set, it should be a stat parameter and
    # not a geom manual setting
    g = geom_abc(weight=4)
    assert "weight" in g.aes_params
    lyr = layer(geom=g)
    assert "weight" in lyr.stat.params

    g = geom_abc(aes(weight="mpg"))
    assert "weight" in g.mapping
    lyr = layer(geom=g)
    assert "weight" in lyr.stat.params


def test_stat_extending():
    class stat_xyz(stat):
        REQUIRED_AES = {"x", "y"}

        def compute_group(self, data, scales):
            return data

    p = ggplot(mtcars, aes("wt", "mpg")) + stat_xyz(geom="point", size=1)

    p.draw_test()  # pyright: ignore[reportAttributeAccessIssue]


def test_calculated_expressions():
    p = ggplot(mtcars, aes(x="factor(cyl)", y="..count..+1")) + geom_bar()
    # No exception
    p._build()


def test_removes_infinite_values():
    wt = mtcars["wt"].to_numpy().copy()
    wt[[0, 5]] = [np.inf, -np.inf]
    data = DataFrame({"wt": wt})
    p = ggplot(data, aes(x="wt")) + geom_bar()

    with pytest.warns(PlotnineWarning) as record:
        p._build()

    def removed_2_row_with_infinites(record):
        for item in record:
            msg = str(item.message).lower()
            if "2 rows" in msg and "non-finite" in msg:
                return True
        return False

    assert removed_2_row_with_infinites(record)
