from __future__ import annotations

from typing import TYPE_CHECKING

from ..doctools import document
from .stat import stat

if TYPE_CHECKING:
    from plotnine._frame import DataFrame
    from plotnine.iapi import pos_scales


@document
class stat_unique(stat):
    """
    Remove duplicates

    {usage}

    Parameters
    ----------
    {common_parameters}

    See Also
    --------
    plotnine.geom_point : The default `geom` for this `stat`.
    """

    DEFAULT_PARAMS = {"geom": "point"}

    def compute_panel(self, data: DataFrame, scales: pos_scales) -> DataFrame:
        return data.unique(maintain_order=True)
