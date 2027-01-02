from __future__ import annotations

import typing
from copy import copy

import narwhals as nw
import numpy as np

from .. import _frame as frame
from .._utils import remove_missing
from ..exceptions import PlotnineError
from .position_dodge import max_count, position_dodge

if typing.TYPE_CHECKING:
    from typing import Literal

    from plotnine._frame import DataFrame
    from plotnine.typing import IntArray


class position_dodge2(position_dodge):
    """
    Dodge overlaps and place objects side-by-side

    This is an enhanced version of
    [](`~plotnine.positions.position_dodge`) that can deal
    with rectangular overlaps that do not share a lower x border.

    Parameters
    ----------
    width :
        Dodging width, when different to the width of the
        individual elements. This is useful when you want
        to align narrow geoms with wider geoms
    preserve :
        Should dodging preserve the total width of all elements
        at a position, or the width of a single element?
    padding :
        Padding between elements at the same position.
        Elements are shrunk by this proportion to allow space
        between them.
    reverse :
        Reverse the default ordering of the groups. This is
        useful if you're rotating both the plot and legend.
    """

    REQUIRED_AES = {"x"}

    def __init__(
        self,
        width: float | None = None,
        preserve: Literal["total", "single"] = "total",
        padding: float = 0.1,
        reverse: bool = False,
    ):
        self.params = {
            "width": width,
            "preserve": preserve,
            "padding": padding,
            "reverse": reverse,
        }

    def setup_params(self, data):
        if (
            ("xmin" not in data.columns)
            and ("xmax" not in data.columns)
            and (self.params["width"] is None)
        ):
            msg = "Width not defined. Set with `position_dodge2(width = ?)`"
            raise PlotnineError(msg)

        params = copy(self.params)

        if params["preserve"] == "total":
            params["n"] = None
            return params

        if "xmin" in data.columns and "xmax" in data.columns:
            data = remove_missing(data, na_rm=True, vars=("xmin", "xmax"))
            counts = (
                np.bincount(find_x_overlaps(gdf)).max()
                for _, gdf in frame.group_split(data, "PANEL")
            )
            params["n"] = max(counts, default=0)
        else:
            data = remove_missing(data, na_rm=True, vars=("x",))
            params["n"] = max_count(data, ["PANEL", "x"])
        return params

    @classmethod
    def compute_panel(cls, data, scales, params):
        if "xmin" in data.columns and "xmax" in data.columns:
            missing = frame.is_missing(data["xmin"])
            missing = missing | frame.is_missing(data["xmax"])
        else:
            missing = frame.is_missing(data["x"])
        if missing.all():
            return data
        if missing.any():
            dodged = cls.collide2(data.filter(~missing), params)
            return frame.concat([dodged, data.filter(missing)])
        return cls.collide2(data, params=params)

    @staticmethod
    def strategy(data, params):
        padding = params["padding"]
        n = params["n"]

        if not all(col in data.columns for col in ["xmin", "xmax"]):
            data = data.with_columns(xmin=nw.col("x"), xmax=nw.col("x"))

        xmin = frame.to_numpy(data["xmin"]).astype(float)
        xmax = frame.to_numpy(data["xmax"]).astype(float)

        # Groups of boxes that share the same position
        xid = find_x_overlaps(data)
        nxid = xid.max()

        # Find newx using xid, i.e. the center of each group of
        # overlapping elements. for boxes, bars, etc. this should
        # be the same as original x, but for arbitrary rects it
        # may not be
        group_min = np.full(nxid, np.inf)
        group_max = np.full(nxid, -np.inf)
        np.fmin.at(group_min, xid - 1, xmin)
        np.fmax.at(group_max, xid - 1, xmax)
        newx = (group_min + group_max)[xid - 1] / 2

        if n is None:
            # If n is None, preserve total widths of elements at
            # each position by dividing widths by the number of
            # elements at that position
            n = np.bincount(xid)[xid]
        new_width = (xmax - xmin) / n

        # Find the total width of each group of elements
        unique_newx = np.unique(newx[~np.isnan(newx)])
        sizes = np.array([new_width[newx == v].sum() for v in unique_newx])

        # Starting xmin for each group of elements
        starts = unique_newx - (sizes / 2)

        # Dodging can produce fractional positions from integer bounds.
        for bound in ("xmin", "xmax"):
            if pd.api.types.is_integer_dtype(data[bound]):
                data[bound] = data[bound].astype(float)

        # Set the elements in place
        for i, start in enumerate(starts, start=1):
            bool_idx = xid == i
            divisions = np.cumsum(np.hstack([start, new_width[bool_idx]]))
            xmin[bool_idx] = divisions[:-1]
            xmax[bool_idx] = divisions[1:]

        # x values get moved to between xmin and xmax
        x = (xmin + xmax) / 2

        # Shrink elements to add space between them
        if len(np.unique(xid)) < len(xid):
            pad_width = new_width * (1 - padding)
            xmin = x - pad_width / 2
            xmax = x + pad_width / 2

        data = frame.assign(data, xmin=xmin, xmax=xmax, x=x)
        if "xend" in data.columns:
            data = frame.assign(data, x=xmin, xend=xmax)

        return data


def find_x_overlaps(df: DataFrame) -> IntArray:
    """
    Group intervals connected by overlaps along the x axis

    Parameters
    ----------
    df :
        Intervals with lower and upper bounds in `xmin` and `xmax`.

    Returns
    -------
    :
        Group numbers in input order, starting at 1 for the leftmost
        group. Intervals that only touch belong to separate groups
        unless another interval overlaps both.
    """
    xmin = frame.to_numpy(df["xmin"])
    xmax = frame.to_numpy(df["xmax"])
    order = np.argsort(xmin, kind="stable")
    right = np.fmax.accumulate(xmax[order])
    starts = np.ones(len(df), dtype=bool)
    starts[1:] = xmin[order[1:]] >= right[:-1]

    groups = np.empty(len(df), dtype=int)
    groups[order] = np.cumsum(starts)
    return groups
