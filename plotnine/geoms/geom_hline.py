from __future__ import annotations

import typing
from warnings import warn

import numpy as np

from .. import _frame as frame
from .._utils import order_as_data_mapping
from ..doctools import document
from ..exceptions import PlotnineWarning
from ..layer import GeneratedData
from ..mapping import aes
from ..mapping._asis import is_asis
from .geom import geom
from .geom_path import geom_path
from .geom_segment import geom_segment

if typing.TYPE_CHECKING:
    from typing import Any

    from matplotlib.axes import Axes

    from plotnine._frame import DataFrame
    from plotnine.coords.coord import coord
    from plotnine.iapi import panel_view
    from plotnine.typing import DataLike


@document
class geom_hline(geom):
    """
    Horizontal line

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
    REQUIRED_AES = {"yintercept"}
    DEFAULT_PARAMS = {"inherit_aes": False}

    draw_legend = staticmethod(geom_path.draw_legend)
    legend_key_size = staticmethod(geom_path.legend_key_size)

    def __init__(
        self,
        mapping: aes | None = None,
        data: DataLike | None = None,
        **kwargs: Any,
    ):
        data, mapping = order_as_data_mapping(data, mapping)
        yintercept = kwargs.pop("yintercept", None)
        if yintercept is not None:
            if mapping:
                warn(
                    "The 'yintercept' parameter has overridden "
                    "the aes() mapping.",
                    PlotnineWarning,
                )
            data = GeneratedData({"yintercept": np.repeat(yintercept, 1)})
            mapping = aes(
                yintercept="I(yintercept)"
                if is_asis(yintercept)
                else "yintercept"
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
            y=data["yintercept"],
            yend=data["yintercept"],
            x=ranges.x[0],
            xend=ranges.x[1],
        )
        data = frame.unique_rows(data)

        for _, gdata in frame.group_split(data, "group"):
            geom_segment.draw_group(
                gdata, panel_params, coord, ax, self.params
            )
