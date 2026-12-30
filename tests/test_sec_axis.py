import numpy as np
import numpy.testing as npt
import pytest

from plotnine import (
    aes,
    dup_axis,
    geom_point,
    ggplot,
    scale_x_continuous,
    scale_x_datetime,
    scale_y_continuous,
    scale_y_log10,
    sec_axis,
)
from plotnine.exceptions import PlotnineError

from .data import DataFrame, mtcars

p0 = ggplot(mtcars, aes("wt", "mpg")) + geom_point()


def test_non_monotonic_transform():
    df = DataFrame({"x": [-5.0, 5.0], "y": [0.0, 1.0]})
    p = (
        ggplot(df, aes("x", "y"))
        + geom_point()
        + scale_x_continuous(sec_axis=sec_axis(lambda x: x**2))
    )
    with pytest.raises(PlotnineError, match="monotonic"):
        p.build()


def test_labels_copy_requires_breaks_copy():
    with pytest.raises(PlotnineError):
        sec_axis(lambda x: x + 1, labels=None)


def test_datetime_rejects_sec_axis():
    with pytest.raises(PlotnineError):
        scale_x_datetime(sec_axis=dup_axis())


def test_facet_wrap_sec_axis_flags():
    from plotnine import facet_wrap

    # gear: 3 panels in a 2x2 grid -> (1,1), (1,2), (2,1)
    built = (p0 + facet_wrap("gear", nrow=2)).build()
    layout = built.layout.layout
    # secondary x on the top edge of each column
    assert list(layout["AXIS_X_SEC"]) == [True, True, False]
    # secondary y on the right edge of each row
    assert list(layout["AXIS_Y_SEC"]) == [False, True, True]
    details = built.layout.get_details()
    assert details[0].axis_x_sec and not details[2].axis_x_sec


def test_facet_grid_sec_axis_flags():
    from plotnine import facet_grid

    # am: 2 rows, gear: 3 cols
    built = (p0 + facet_grid("am", "gear")).build()
    layout = built.layout.layout
    is_top = layout["ROW"] == layout["ROW"].min()
    is_right = layout["COL"] == layout["COL"].max()
    assert list(layout["AXIS_X_SEC"]) == is_top.to_list()
    assert list(layout["AXIS_Y_SEC"]) == is_right.to_list()


def test_facet_null_sec_axis_flags():
    built = p0.build()
    details = built.layout.get_details()[0]
    assert details.axis_x_sec and details.axis_y_sec


def test_coord_trans_sec_axis():
    from plotnine import coord_trans

    built = (
        p0
        + scale_y_continuous(sec_axis=sec_axis(lambda y: y * 2))
        + coord_trans(y="log10")
    ).build()
    sec = built.layout.panel_params[0].y.sec
    # The coordinate transform moves the secondary positions exactly
    # like the primary breaks: position = log10(value / 2)
    values = np.array([float(l) for l in sec.labels])
    npt.assert_allclose(sec.breaks, np.log10(values / 2), rtol=1e-4)


def test_dup_axis_x():
    p = p0 + scale_x_continuous(sec_axis=dup_axis())
    assert p == "dup_axis_x"


def test_sec_axis_y():
    p = p0 + scale_y_continuous(
        name="miles/gallon",
        sec_axis=sec_axis(lambda y: y * 0.4251, name="km/litre"),
    )
    assert p == "sec_axis_y"


def test_sec_axis_log10():
    p = p0 + scale_y_log10(sec_axis=sec_axis(lambda y: y * 100))
    assert p == "sec_axis_log10"


def test_primary_top_sec_bottom():
    p = p0 + scale_x_continuous(position="top", sec_axis=dup_axis())
    assert p == "primary_top_sec_bottom"


def test_coord_flip_sec_axis():
    from plotnine import coord_flip

    p = (
        p0
        + scale_y_continuous(sec_axis=sec_axis(lambda y: y * 2))
        + coord_flip()
    )
    assert p == "coord_flip_sec_axis"


def test_facet_grid_sec_axis():
    from plotnine import facet_grid

    p = p0 + facet_grid("am", "gear") + scale_x_continuous(sec_axis=dup_axis())
    assert p == "facet_grid_sec_axis"


def test_facet_wrap_sec_axis():
    from plotnine import facet_wrap

    p = (
        p0
        + facet_wrap("gear")
        + scale_y_continuous(sec_axis=sec_axis(lambda y: y * 2, name="2x"))
    )
    assert p == "facet_wrap_sec_axis"


def test_secondary_axis_resolves_its_name():
    # Matplotlib resolves tick and limit operations through the panel's named
    # axes. Preserve distinct names for the primary and secondary axes.
    plot = p0 + scale_y_continuous(sec_axis=dup_axis())
    plot.draw_test()
    ax = plot.axs[0]

    assert ax._axis_map["sec_y"] is ax.sec_yaxis
    assert ax.sec_yaxis._get_axis_name() == "sec_y"
    assert ax._axis_map["y"] is ax.yaxis


def test_labels_of_breaks_outside_range_are_dropped():
    df = DataFrame({"x": [20.0, 80.0], "y": [0.0, 1.0]})
    p = (
        ggplot(df, aes("x", "y"))
        + geom_point()
        + scale_x_continuous(
            limits=(20, 80),
            sec_axis=sec_axis(
                lambda v: v,
                breaks=[0, 20, 40, 60, 80, 100],
                labels=[
                    "zero",
                    "twenty",
                    "forty",
                    "sixty",
                    "eighty",
                    "hundred",
                ],
            ),
        )
    )
    sec = p.build().layout.panel_params[0].x.sec
    assert sec.breaks == [20.0, 40.0, 60.0, 80.0]
    assert sec.labels == ["twenty", "forty", "sixty", "eighty"]
