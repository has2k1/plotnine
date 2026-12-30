from __future__ import annotations

import typing
from warnings import warn

import numpy as np

from .. import _frame as frame
from .._utils import SIZE_FACTOR, order_as_data_mapping, to_rgba
from ..doctools import document
from ..exceptions import PlotnineWarning
from ..layer import GeneratedData
from ..mapping import aes
from ..mapping._asis import is_asis
from .geom import geom
from .geom_segment import geom_segment

if typing.TYPE_CHECKING:
    from typing import Any

    from matplotlib.axes import Axes
    from matplotlib.offsetbox import DrawingArea

    from plotnine._frame import DataFrame
    from plotnine.coords.coord import coord
    from plotnine.iapi import panel_view
    from plotnine.layer import layer
    from plotnine.typing import DataLike


@document
class geom_vline(geom):
    """
    Vertical line

    {usage}

    Parameters
    ----------
    {common_parameters}
    """

    DEFAULT_AES = {
        "color": "black",
        "linetype": "solid",
        "size": 0.5,
        "alpha": 1,
    }
    REQUIRED_AES = {"xintercept"}
    DEFAULT_PARAMS = {"inherit_aes": False}

    legend_key_size = staticmethod(geom_segment.legend_key_size)

    def __init__(
        self,
        mapping: aes | None = None,
        data: DataLike | None = None,
        **kwargs: Any,
    ):
        data, mapping = order_as_data_mapping(data, mapping)
        xintercept = kwargs.pop("xintercept", None)
        if xintercept is not None:
            if mapping:
                warn(
                    "The 'xintercept' parameter has overridden "
                    "the aes() mapping.",
                    PlotnineWarning,
                )
            data = GeneratedData({"xintercept": np.repeat(xintercept, 1)})
            mapping = aes(
                xintercept="I(xintercept)"
                if is_asis(xintercept)
                else "xintercept"
            )
            kwargs["show_legend"] = False

        geom.__init__(self, mapping, data, **kwargs)

    def draw_panel(
        self,
        data: DataFrame,
        panel_params: panel_view,
        coord: coord,
        ax: Axes,
    ) -> None:
        """
        Plot all groups
        """
        ranges = coord.backtransform_range(panel_params)
        data = frame.assign(
            data,
            x=data["xintercept"],
            xend=data["xintercept"],
            y=ranges.y[0],
            yend=ranges.y[1],
        )
        data = frame.unique_rows(data)

        for _, gdata in frame.group_split(data, "group"):
            geom_segment.draw_group(
                gdata, panel_params, coord, ax, self.params
            )

    @staticmethod
    def draw_legend(
        data: dict[str, Any], da: DrawingArea, lyr: layer
    ) -> DrawingArea:
        """
        Draw a vertical line in the legend key

        Parameters
        ----------
        data :
            Aesthetic values for the key.
        da :
            Canvas on which to draw the key.
        lyr :
            Layer represented by the key.

        Returns
        -------
        :
            The canvas with the vertical line added.
        """
        from matplotlib.lines import Line2D

        x = [0.5 * da.width] * 2
        y = [0, da.height]
        linewidth = data["size"] * SIZE_FACTOR
        color = to_rgba(data["color"], data["alpha"])
        key = Line2D(
            x,
            y,
            linestyle=data["linetype"],
            linewidth=linewidth,
            color=color,
            solid_capstyle="butt",
            antialiased=False,
        )
        da.add_artist(key)
        return da
