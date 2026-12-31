from __future__ import annotations

import typing

import narwhals as nw
import numpy as np

from .. import _frame as frame
from .._utils import SIZE_FACTOR, to_rgba
from ..doctools import document
from .geom import geom
from .geom_polygon import _draw_polygons, _has_hatch, geom_polygon

if typing.TYPE_CHECKING:
    from typing import Any

    from matplotlib.axes import Axes

    from plotnine._frame import DataFrame
    from plotnine.coords.coord import coord
    from plotnine.iapi import panel_view


@document
class geom_rect(geom):
    """
    Rectangles

    {usage}

    Parameters
    ----------
    {common_parameters}
    """

    _aesthetics_doc = r"""
    {aesthetics_table}

    **Aesthetics Descriptions**

    `hatch`

    :   A pattern of strokes drawn over the fill, built from the characters
        `-`, `+`, `|`, `/`, `\`, `x`, `X`, `o`, `O`, `.` and `*`. Repeating
        a character makes that pattern denser, and characters can be
        combined, e.g. `'//'`, `'xx'`, `'.o'`. The strokes use the `color`
        and `alpha` aesthetics. Leave `color` unset for black strokes
        without an outline. Set `color="none"` to hide the strokes.

        A legend key is much smaller than the shapes it stands for, so the
        pattern is repeated in the key until it reads at that size. Expect a
        key to look denser than the shapes when the key is small.
    """

    DEFAULT_AES = {
        "color": None,
        "fill": "#595959",
        "hatch": None,
        "linetype": "solid",
        "size": 0.5,
        "alpha": 1,
    }
    REQUIRED_AES = {"xmax", "xmin", "ymax", "ymin"}
    DEFAULT_PARAMS = {"hatch_linewidth": None}

    draw_legend = staticmethod(geom_polygon.draw_legend)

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
        if not coord.is_linear:
            data = _rectangles_to_polygons(data)
            # Each rectangle is its own closed polygon. Grouping by the
            # `group` aesthetic would merge a stacked bar's segments into one
            # open path, and coord.munch would then bend the join between
            # consecutive rectangles into a spurious spike.
            data = frame.assign(
                data, group=np.repeat(np.arange(len(data) // 4), 4)
            )
            for _, gdata in frame.group_split(data, "group"):
                geom_polygon.draw_group(
                    gdata, panel_params, coord, ax, self.params
                )
        else:
            self.draw_group(data, panel_params, coord, ax, self.params)

    @staticmethod
    def draw_group(
        data: DataFrame,
        panel_params: panel_view,
        coord: coord,
        ax: Axes,
        params: dict[str, Any],
    ) -> None:
        data = coord.transform(data, panel_params, munch=True)
        fill_rects(data, ax, params)


def fill_rects(
    data: DataFrame,
    ax: Axes,
    params: dict[str, Any],
) -> None:
    """
    Draw rectangles from panel-coordinate data

    Parameters
    ----------
    data :
        Rectangle data in panel coordinates.
    ax :
        Axes on which to draw the rectangles.
    params :
        Geom and stat parameters used to style the rectangles.
    """
    from matplotlib.collections import PolyCollection

    linewidth = frame.to_numpy(data["size"]) * SIZE_FACTOR
    limits = zip(
        frame.to_numpy(data["xmin"]),
        frame.to_numpy(data["xmax"]),
        frame.to_numpy(data["ymin"]),
        frame.to_numpy(data["ymax"]),
    )
    verts = [[(l, b), (l, t), (r, t), (r, b)] for (l, r, b, t) in limits]
    alpha = data["alpha"].to_list()
    colour = data["color"]
    missing = frame.numpy_missing_mask(colour)
    if missing.all():
        edgecolor = None
    elif missing.any():
        edgecolor = ["none" if na else c for c, na in zip(colour, missing)]
    else:
        edgecolor = colour.to_list()

    hatches = ()
    if _has_hatch(data):
        hatches = zip(data["hatch"], colour, alpha)

    _draw_polygons(
        ax,
        verts,
        params,
        PolyCollection,
        facecolor=to_rgba(data["fill"], alpha),
        edgecolor=edgecolor,
        linestyle=data["linetype"].to_list(),
        linewidth=linewidth,
        hatches=hatches,
    )


def _rectangles_to_polygons(df: DataFrame) -> DataFrame:
    """
    Convert each rectangle to four polygon vertices

    Parameters
    ----------
    df :
        Rectangle bounds in `xmin`, `xmax`, `ymin` and `ymax`, along
        with any other aesthetics.

    Returns
    -------
    :
        Vertex coordinates in `x` and `y`, with the other aesthetics
        repeated for each vertex.
    """
    n = len(df)

    # Helper indexing arrays
    xmin_idx = np.tile([True, True, False, False], n)
    xmax_idx = ~xmin_idx
    ymin_idx = np.tile([True, False, False, True], n)
    ymax_idx = ~ymin_idx

    # There are 2 x and 2 y values for each of xmin, xmax, ymin & ymax
    # The positions are as layed out in the indexing arrays
    # x and y values
    x = np.empty(n * 4)
    y = np.empty(n * 4)
    x[xmin_idx] = frame.to_numpy(df["xmin"]).repeat(2)
    x[xmax_idx] = frame.to_numpy(df["xmax"]).repeat(2)
    y[ymin_idx] = frame.to_numpy(df["ymin"]).repeat(2)
    y[ymax_idx] = frame.to_numpy(df["ymax"]).repeat(2)

    # Aesthetic columns and others
    other_cols = sorted(
        set(df.columns) - {"x", "y", "xmin", "xmax", "ymin", "ymax"}
    )
    others = frame.take(df.select(other_cols), np.repeat(np.arange(n), 4))
    xy = frame.new({"x": x, "y": y}, backend=df.implementation)
    if not other_cols:
        return xy
    return nw.concat([xy, others], how="horizontal")
