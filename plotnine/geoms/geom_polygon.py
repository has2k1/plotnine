from __future__ import annotations

import typing

import narwhals as nw
import numpy as np

from .. import _frame as frame
from .._mpl.hatch import set_hatch_style
from .._utils import SIZE_FACTOR, has_alpha_channel, to_rgba
from ..doctools import document
from ..exceptions import PlotnineError
from .geom import geom
from .geom_path import geom_path

if typing.TYPE_CHECKING:
    from collections.abc import Iterable, Iterator, Sequence
    from typing import Any

    import numpy.typing as npt
    from matplotlib.axes import Axes
    from matplotlib.collections import PathCollection, PolyCollection
    from matplotlib.offsetbox import DrawingArea
    from matplotlib.path import Path

    from plotnine._frame import DataFrame
    from plotnine.coords.coord import coord
    from plotnine.iapi import panel_view
    from plotnine.layer import layer

    _RGBA = tuple[float, float, float, float]


# key side (pt) at which a one-character pattern reads as a pattern on its own
HATCH_KEY_SIZE = 32
_VALID_HATCH = set(r"-+|/\xXoO.*")


@document
class geom_polygon(geom):
    """
    Polygon, a filled path

    {usage}

    Parameters
    ----------
    {common_parameters}

    Notes
    -----
    All paths in the same `group` aesthetic value make up a polygon.
    """

    _aesthetics_doc = """
    {aesthetics_table}

    **Aesthetics Descriptions**

    `hatch`

    :   Set a pattern such as `hatch="//"` or map a discrete variable
        to `hatch`. Strokes use `color` and `alpha`. Leave `color` unset
        for black strokes without an outline.

    `subgroup`

    :   Identify the rings within one `group`. The first ring forms the
        exterior; each later ring with the opposite winding direction
        forms a hole.
    """

    DEFAULT_AES = {
        "alpha": 1,
        "color": None,
        "fill": "#333333",
        "hatch": None,
        "linetype": "solid",
        "size": 0.5,
    }
    REQUIRED_AES = {"x", "y"}
    DEFAULT_PARAMS = {"hatch_linewidth": None}

    legend_key_size = staticmethod(geom_path.legend_key_size)

    def handle_na(self, data: DataFrame) -> DataFrame:
        return data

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
        self.draw_group(data, panel_params, coord, ax, self.params)

    @staticmethod
    def draw_group(
        data: DataFrame,
        panel_params: panel_view,
        coord: coord,
        ax: Axes,
        params: dict[str, Any],
    ) -> None:
        from matplotlib.collections import PathCollection, PolyCollection

        has_subgroups = "subgroup" in data.columns
        if not coord.is_linear:
            # Close each ring before munching. Matplotlib closes the
            # transformed polygon with a straight segment; we need the
            # closing edge to be curved in the transformed space too.
            by = ["group", "subgroup"] if has_subgroups else "group"
            indices = frame.group_indices(
                data, by, drop_missing=False, sort=False
            )
            order = np.concatenate([np.append(idx, idx[0]) for idx in indices])
            data = frame.take(data, order)

        data = coord.transform(data, panel_params, munch=True)
        data = data.with_columns(linewidth=nw.col("size") * SIZE_FACTOR)

        # Each group is a polygon with a single facecolor
        # with potentially an edgecolor for every edge.
        polygons = []
        facecolor = []
        edgecolor = []
        linestyle = []
        linewidth = []
        has_hatch = _has_hatch(data)
        hatches = []

        # Some stats may order the data in ways that prevent
        # objects from occluding other objects. We do not want
        # to undo that order.
        for _, df in frame.group_split(data, "group", sort=False):
            alpha = df["alpha"].item(0)
            color = df["color"].item(0)
            fill = to_rgba(df["fill"].item(0), alpha)
            if has_subgroups:
                rings = frame.group_split(
                    df, "subgroup", drop_missing=False, sort=False
                )
                polygons.append(
                    compound_path(
                        [ring.select("x", "y").to_numpy() for _, ring in rings]
                    )
                )
            else:
                polygons.append(
                    tuple(
                        zip(frame.to_numpy(df["x"]), frame.to_numpy(df["y"]))
                    )
                )
            facecolor.append("none" if fill is None else fill)
            edgecolor.append(
                "none"
                if frame.is_missing_scalar(color) or color == ""
                else color
            )
            linestyle.append(df["linetype"].item(0))
            linewidth.append(df["linewidth"].item(0))
            if has_hatch:
                hatches.append((df["hatch"].item(0), color, alpha))

        _draw_polygons(
            ax,
            polygons,
            params,
            PathCollection if has_subgroups else PolyCollection,
            facecolor=facecolor,
            edgecolor=edgecolor,
            linestyle=linestyle,
            linewidth=linewidth,
            hatches=hatches,
        )

    @staticmethod
    def draw_legend(
        data: dict[str, Any], da: DrawingArea, lyr: layer
    ) -> DrawingArea:
        """
        Draw a rectangle in the box

        Parameters
        ----------
        data : Series
            Data Row
        da : DrawingArea
            Canvas
        lyr : layer
            Layer

        Returns
        -------
        out : DrawingArea
        """
        from matplotlib.patches import Rectangle

        # We take into account that the linewidth
        # bestrides the boundary of the rectangle
        linewidth = data["size"] * SIZE_FACTOR
        linewidth = np.min([linewidth, da.width / 4, da.height / 4])

        edgecolor = data["color"]
        if frame.is_missing_scalar(edgecolor) or edgecolor == "":
            edgecolor = "none"
            linewidth = 0

        facecolor = to_rgba(data["fill"], data["alpha"])
        if facecolor is None:
            facecolor = "none"

        rect = Rectangle(
            (linewidth / 2, linewidth / 2),
            width=da.width - linewidth,
            height=da.height - linewidth,
            linewidth=linewidth,
            linestyle=data["linetype"],
            facecolor=facecolor,
            edgecolor=edgecolor,
            capstyle="projecting",
        )
        da.add_artist(rect)

        hatch = data.get("hatch")
        if not isinstance(hatch, str) or not hatch:
            return da
        stroke = _hatch_colour(data["color"], data["alpha"])
        if stroke is None:
            return da

        # Repeat the pattern so it remains visible in small keys.
        size = max(min(da.width, da.height), 1)
        reps = max(1, round(HATCH_KEY_SIZE / size))
        # Keep the outline opaque when the hatch is translucent.
        overlay = Rectangle(
            rect.get_xy(),
            rect.get_width(),
            rect.get_height(),
            facecolor="none",
            linewidth=0,
            hatch="".join(c * reps for c in hatch),
        )
        hatch_linewidth = lyr.geom.params.get("hatch_linewidth")
        set_hatch_style(overlay, stroke, hatch_linewidth)
        da.add_artist(overlay)
        return da


def _has_hatch(data: DataFrame) -> bool:
    """
    Check for hatch values that need drawing or validation
    """
    if "hatch" not in data.columns:
        return False
    patterns = data["hatch"]
    if patterns.null_count() == len(patterns):
        return False
    if patterns.dtype == nw.String or frame.is_categorical(patterns):
        return bool((patterns.drop_nulls() != "").any())
    return not frame.is_missing(patterns).all()


def _hatch_colour(color: Any, alpha: float) -> _RGBA | None:
    """
    Resolve the stroke colour, omitting fully transparent hatches
    """
    import matplotlib.colors as mcolors

    if frame.is_missing_scalar(color):
        color = "black"
    try:
        rgba = mcolors.to_rgba(color)
    except ValueError:
        # Plotnine also accepts names outside Matplotlib's colour set.
        rgba = mcolors.to_rgba(to_rgba(color, alpha))
    else:
        if rgba[3] == 1 and not has_alpha_channel(color):
            rgba = (*rgba[:3], alpha)
    return rgba if rgba[3] else None


def _visible_hatches(
    hatches: Iterable[tuple[Any, Any, float]],
) -> Iterator[tuple[int, str, _RGBA]]:
    """
    Yield each visible hatch with its original polygon index and stroke colour
    """
    for i, (pattern, color, alpha) in enumerate(hatches):
        if frame.is_missing_scalar(pattern):
            continue
        if not isinstance(pattern, str):
            raise PlotnineError(
                f"Cannot interpret hatch pattern {pattern!r}. Hatch must be "
                "a string (e.g. '/', '//', 'xx', '.o'). If you mapped a "
                "variable to hatch, ensure it is a string column."
            )
        if not pattern:
            continue
        invalid = set(pattern) - _VALID_HATCH
        if invalid:
            raise PlotnineError(
                f"Cannot interpret hatch pattern {pattern!r}: "
                f"{''.join(sorted(invalid))!r} is not a hatch character. "
                r"Valid characters are '-+|/\xXoO.*'."
            )

        stroke = _hatch_colour(color, alpha)
        if stroke is not None:
            yield i, pattern, stroke


def _draw_polygons(
    ax: Axes,
    polygons: Sequence[Any],
    params: dict[str, Any],
    cls: type[PathCollection | PolyCollection],
    *,
    facecolor: Sequence[Any],
    edgecolor: Sequence[Any] | None,
    linestyle: Sequence[Any],
    linewidth: Sequence[float] | npt.NDArray[Any],
    hatches: Iterable[tuple[Any, Any, float]],
) -> None:
    """
    Draw polygons in data order so later fills cover earlier hatches
    """

    def draw_faces_and_edges(rows: slice) -> None:
        ax.add_collection(
            cls(
                polygons[rows],
                facecolors=facecolor[rows],
                edgecolors=edgecolor[rows]
                if edgecolor is not None
                else "none",
                linestyles=linestyle[rows],
                linewidths=linewidth[rows],
                zorder=params["zorder"],
                rasterized=params["raster"],
            )
        )

    def draw_hatch(i: int, pattern: str, stroke: _RGBA) -> None:
        overlay = cls(
            [polygons[i]],
            facecolors="none",
            linewidths=0,
            hatch=pattern,
            zorder=params["zorder"],
            rasterized=params["raster"],
        )
        set_hatch_style(overlay, stroke, params.get("hatch_linewidth"))
        ax.add_collection(overlay)

    # Matplotlib allows only one hatch pattern per collection.
    first_undrawn = 0
    for i, pattern, stroke in _visible_hatches(hatches):
        draw_faces_and_edges(slice(first_undrawn, i + 1))
        draw_hatch(i, pattern, stroke)
        first_undrawn = i + 1

    if first_undrawn < len(polygons):
        draw_faces_and_edges(slice(first_undrawn, None))


def compound_path(rings: list[npt.NDArray[Any]]) -> Path:
    """
    Combine polygon rings into one path

    Under the non-zero winding rule, a ring whose direction opposes its
    enclosing ring forms a hole.
    """
    from matplotlib.path import Path

    vertices = np.concatenate([np.vstack([r, r[:1]]) for r in rings])
    codes = np.concatenate(
        [
            [Path.MOVETO, *[Path.LINETO] * (len(r) - 1), Path.CLOSEPOLY]
            for r in rings
        ]
    )
    return Path(vertices, codes)
