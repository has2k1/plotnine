from __future__ import annotations

import typing

import numpy as np

from .. import _frame as frame
from ..doctools import document
from ..exceptions import PlotnineError
from .geom import geom
from .geom_path import geom_path

if typing.TYPE_CHECKING:
    from typing import Any

    from matplotlib.axes import Axes

    from plotnine._frame import DataFrame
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
        data: DataFrame,
        panel_params: panel_view,
        coord: coord,
        ax: Axes,
        params: dict[str, Any],
    ) -> None:
        direction = params["direction"]
        n = len(data)
        data = frame.sort(data, "x")
        x = frame.to_numpy(data["x"])
        y = frame.to_numpy(data["y"])

        if direction == "vh":
            # create stepped path -- interleave x with
            # itself and y with itself
            xidx = np.repeat(range(n), 2)[:-1]
            yidx = np.repeat(range(n), 2)[1:]
            new_x, new_y = x[xidx], y[yidx]
            aes_idx = xidx
        elif direction == "hv":
            xidx = np.repeat(range(n), 2)[1:]
            yidx = np.repeat(range(n), 2)[:-1]
            new_x, new_y = x[xidx], y[yidx]
            aes_idx = yidx
        elif direction == "mid":
            xidx = np.repeat(range(n - 1), 2)
            yidx = np.repeat(range(n), 2)
            diff = x[1::] - x[:-1:]
            mid_x = x[:-1:] + diff / 2
            new_x = np.hstack([x[0], mid_x[xidx], x[-1]])
            new_y = y[yidx]
            aes_idx = yidx
        else:
            raise PlotnineError(f"Invalid direction `{direction}`")

        path_data = frame.new(
            {"x": new_x, "y": new_y}, backend=data.implementation
        )
        # Each step segment takes the aesthetics of the observation
        # that it starts from.
        other_cols = [c for c in data.columns if c not in ("x", "y")]
        others = frame.to_backend(
            frame.take(data.select(other_cols), aes_idx),
            path_data.implementation,
        )
        path_data = path_data.with_columns(
            *(others[c] for c in others.columns)
        )

        cols = sorted(
            {"color", "size", "linetype", "alpha"} & set(data.columns)
        )
        varying = any(data[c].n_unique() > 1 for c in cols)
        params = {**params, "constant": not varying}
        geom_path.draw_group(path_data, panel_params, coord, ax, params)
