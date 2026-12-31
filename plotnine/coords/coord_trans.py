from __future__ import annotations

from types import SimpleNamespace as NS
from typing import TYPE_CHECKING, cast
from warnings import warn

import numpy as np

from .. import _frame as frame
from ..exceptions import PlotnineWarning
from ..iapi import panel_ranges, panel_view
from ..positions.position import transform_position
from .coord import coord, dist_euclidean

if TYPE_CHECKING:
    from typing import Literal

    from mizani.transforms import trans

    from plotnine._frame import DataFrame
    from plotnine.iapi import scale_position_view
    from plotnine.scales.scale_xy import ScaleX, ScaleY
    from plotnine.typing import (
        FloatArray,
        FloatArrayLike,
        TFloatArrayLike,
    )


class coord_trans(coord):
    """
    Transformed cartesian coordinate system

    Parameters
    ----------
    x : str | trans
        Name of transform or `trans` class to transform the x axis
    y : str | trans
        Name of transform or `trans` class to transform the y axis
    xlim : tuple[float, float]
        Limits for x axis. If None, then they are automatically computed.
    ylim : tuple[float, float]
        Limits for y axis. If None, then they are automatically computed.
    expand : bool
        If `True`, expand the coordinate axes by some factor. If `False`,
        use the limits from the data.
    """

    trans_x: trans
    trans_y: trans

    def __init__(
        self,
        x: str | trans = "identity",
        y: str | trans = "identity",
        xlim: tuple[float, float] | None = None,
        ylim: tuple[float, float] | None = None,
        expand: bool = True,
    ):
        from mizani.transforms import gettrans

        self.trans_x = gettrans(x)
        self.trans_y = gettrans(y)
        self.limits = NS(x=xlim, y=ylim)
        self.expand = expand

    def transform(
        self, data: DataFrame, panel_params: panel_view, munch: bool = False
    ) -> DataFrame:
        from mizani.bounds import squish_infinite

        if not self.is_linear and munch:
            data = self.munch(data, panel_params)

        def trans_x(col: FloatArray) -> FloatArray:
            result = transform_value(self.trans_x, col)
            if frame.numpy_missing_mask(result).any():
                warn(
                    "Coordinate transform of x aesthetic "
                    "created one or more NaN values.",
                    PlotnineWarning,
                )
            return result

        def trans_y(col: FloatArray) -> FloatArray:
            result = transform_value(self.trans_y, col)
            if frame.numpy_missing_mask(result).any():
                warn(
                    "Coordinate transform of y aesthetic "
                    "created one or more NaN values.",
                    PlotnineWarning,
                )
            return result

        data = transform_position(data, trans_x, trans_y)
        return transform_position(data, squish_infinite, squish_infinite)

    def backtransform_range(self, panel_params: panel_view) -> panel_ranges:
        return panel_ranges(
            x=self.trans_x.inverse(panel_params.x.range),
            y=self.trans_y.inverse(panel_params.y.range),
        )

    def panel_fraction_to_data(
        self,
        fractions: FloatArrayLike,
        panel_params: panel_view,
        dimension: Literal["x", "y"],
    ) -> FloatArray:
        """
        Convert panel fractions to data coordinates

        Measure the fraction in transformed drawing space, then invert it
        before storing it in the data column that this coordinate system
        transforms again during drawing.

        Parameters
        ----------
        fractions :
            Fractions where 0 and 1 mark the panel edges along
            `dimension`. Values outside that range fall outside the
            panel.
        panel_params :
            Panel ranges and breaks.
        dimension :
            Data dimension represented by the fractions.
        """
        trans = self.trans_x if dimension == "x" else self.trans_y
        lo, hi = getattr(panel_params, dimension).range
        value = lo + np.asarray(fractions, dtype=float) * (hi - lo)
        return trans.inverse(value)

    def setup_panel_params(self, scale_x, scale_y) -> panel_view:
        """
        Compute the range and break information for the panel
        """

        def get_scale_view(
            scale: ScaleX | ScaleY, limits: tuple[float, float], trans: trans
        ) -> scale_position_view:
            coord_limits = trans.transform(limits) if limits else limits

            expansion = scale.default_expansion(expand=self.expand)
            ranges = scale.expand_limits(
                scale.final_limits,  # pyright: ignore[reportArgumentType]
                expansion,
                coord_limits,
                trans,
            )
            sv = scale.view(
                limits=coord_limits,
                range=ranges.range,
            )
            sv.range = tuple(sorted(ranges.range_coord))  # type: ignore
            breaks = cast("tuple[float, float]", sv.breaks)
            sv.breaks = transform_value(trans, breaks)
            sv.minor_breaks = transform_value(trans, sv.minor_breaks)
            if sv.sec is not None:
                sv.sec.breaks = transform_value(trans, sv.sec.breaks)
            return sv

        out = panel_view(
            x=get_scale_view(scale_x, self.limits.x, self.trans_x),
            y=get_scale_view(scale_y, self.limits.y, self.trans_y),
        )
        return out

    def distance(
        self,
        x: FloatArray,
        y: FloatArray,
        panel_params: panel_view,
    ) -> FloatArray:
        max_dist = dist_euclidean(panel_params.x.range, panel_params.y.range)[
            0
        ]
        xt = self.trans_x.transform(x)
        yt = self.trans_y.transform(y)
        return dist_euclidean(xt, yt) / max_dist


def transform_value(trans: trans, value: TFloatArrayLike) -> TFloatArrayLike:
    """
    Transform value
    """
    return trans.transform(value)
