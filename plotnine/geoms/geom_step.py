from __future__ import annotations

import typing

import numpy as np

from ..doctools import document
from ..exceptions import PlotnineError
from .geom import geom
from .geom_path import geom_path

if typing.TYPE_CHECKING:
    from typing import Any

    import pandas as pd
    from matplotlib.axes import Axes

    from plotnine.coords.coord import coord
    from plotnine.iapi import panel_view


@document
class geom_step(geom_path):
    """
    Stepped connected points

    {usage}

    Parameters
    ----------
    {common_parameters}
    direction : Literal["hv", "vh", "mid"], default="hv"
        horizontal-vertical steps,
        vertical-horizontal steps or steps half-way between adjacent
        x values.

    See Also
    --------
    plotnine.geom_path : For documentation of extra parameters.
    """

    DEFAULT_PARAMS = {"direction": "hv"}

    draw_panel = geom.draw_panel

    @staticmethod
    def draw_group(
        data: pd.DataFrame,
        panel_params: panel_view,
        coord: coord,
        ax: Axes,
        params: dict[str, Any],
    ):
        direction = params["direction"]
        n = len(data)
        data = data.sort_values("x", kind="mergesort")
        x = data["x"].to_numpy()
        y = data["y"].to_numpy()
        # Each step takes its style from the observation where it starts.
        rows = np.repeat(range(n), 2)

        if direction == "vh":
            new_x, new_y = x[rows[:-1]], y[rows[1:]]
            rows = rows[:-1]
        elif direction == "hv":
            new_x, new_y = x[rows[1:]], y[rows[:-1]]
            rows = rows[:-1]
        elif direction == "mid":
            diff = x[1::] - x[:-1:]
            mid_x = x[:-1:] + diff / 2
            new_x = np.hstack([x[0], mid_x.repeat(2), x[-1]])
            new_y = y[rows]
        else:
            raise PlotnineError(f"Invalid direction `{direction}`")

        path_data = data.iloc[rows].reset_index(drop=True)
        path_data["x"] = new_x
        path_data["y"] = new_y
        styles = ["color", "size", "linetype", "alpha"]
        params = {
            **params,
            "constant": len(data[styles].drop_duplicates()) == 1,
        }
        geom_path.draw_group(path_data, panel_params, coord, ax, params)
