from __future__ import annotations

import sys
from typing import TYPE_CHECKING

import numpy as np

from .. import _frame as frame
from .._utils import array_kind
from ..exceptions import PlotnineError
from ..geoms import geom_blank
from ..layer import GeneratedData
from ..mapping.aes import ALL_AESTHETICS, aes
from ..scales.scale_hatch import scale_hatch
from ..scales.scales import make_scale

if TYPE_CHECKING:
    from typing import Any

    from plotnine.ggplot import ggplot
    from plotnine.scales.scale import scale


# By adding limits, we create a scale of the appropriate type
class _lim:
    aesthetic: str

    def __init__(self, *limits: Any) -> None:
        if not limits:
            msg = "{}lim(), is missing limits"
            raise PlotnineError(msg.format(self.aesthetic))
        self.limits = limits[0] if len(limits) == 1 else limits

    def get_scale(self, plot: ggplot) -> scale:
        """Choose a scale for the limits and the plot's aesthetic mapping"""
        limits = self.limits
        # The duration transform expects Python timedeltas.
        if any(isinstance(v, np.timedelta64) for v in limits):
            limits = tuple(
                v.astype("m8[us]").item()
                if isinstance(v, np.timedelta64)
                else v
                for v in limits
            )

        # Keep the full datetime precision for the transform. Only the
        # backend needs Python datetimes to infer the scale type.
        values = [
            v.astype("M8[us]").item() if isinstance(v, np.datetime64) else v
            for v in limits
        ]
        series = frame.series(values, backend=plot._frame_backend)

        if not any(x is None for x in limits) and limits[0] > limits[1]:
            trans = "reverse"
        elif array_kind.continuous(series):
            trans = "identity"
        elif array_kind.discrete(series):
            trans = None
        elif array_kind.datetime(series):
            trans = "datetime"
        elif array_kind.timedelta(series):
            trans = "timedelta"
        else:
            msg = f"Unknown type {type(limits[0])} of limits"
            raise TypeError(msg)

        # Numeric limits can name discrete levels in a factor mapping.
        for layer in plot.layers:
            if self.aesthetic in layer.geom.aes_params:
                continue
            mapping = layer.mapping
            if layer.inherit_aes:
                mapping = mapping.inherit(plot.mapping)
            value = mapping.get(self.aesthetic)
            if isinstance(value, str) and (
                "factor(" in value or "Categorical(" in value
            ):
                series = frame.categorical(
                    series, backend=series.implementation
                )
                break
        return make_scale(self.aesthetic, series, limits=limits, trans=trans)

    def __radd__(self, other):
        scale = self.get_scale(other)
        if not other.layers:
            scale._pending_limits = self
        other.scales.append(scale)
        return other


class xlim(_lim):
    """
    Set x-axis limits

    Parameters
    ----------
    *limits :
        Min and max limits. Must be of size 2.
        You can also pass two values e.g
        `xlim(40, 100)`
    """

    aesthetic = "x"


class ylim(_lim):
    """
    Set y-axis limits

    Parameters
    ----------
    *limits :
        Min and max limits. Must be of size 2.
        You can also pass two values e.g
        `ylim(40, 100)`

    Notes
    -----
    If the 2nd value of `limits` is less than
    the first, a reversed scale will be created.
    """

    aesthetic = "y"


class alphalim(_lim):
    """
    Alpha limits
    """

    aesthetic = "alpha"


class colorlim(_lim):
    """
    Color limits
    """

    aesthetic = "color"


class filllim(_lim):
    """
    Fill limits
    """

    aesthetic = "fill"


class hatchlim(_lim):
    """Hatch levels in legend order"""

    aesthetic = "hatch"

    def get_scale(self, plot: ggplot) -> scale_hatch:
        """Treat hatch limits as discrete levels even when numeric"""
        return scale_hatch(limits=self.limits)


class linetypelim(_lim):
    """
    Linetype limits
    """

    aesthetic = "linetype"


class shapelim(_lim):
    """
    Shapee limits
    """

    aesthetic = "shape"


class sizelim(_lim):
    """
    Size limits
    """

    aesthetic = "size"


class strokelim(_lim):
    """
    Stroke limits
    """

    aesthetic = "stroke"


class lims:
    """
    Set aesthetic limits

    Parameters
    ----------
    kwargs :
        Aesthetic and the values of the limits.
        e.g `x=(40, 100)`

    Notes
    -----
    If the 2nd value of `limits` is less than
    the first, a reversed scale will be created.
    """

    def __init__(self, **kwargs):
        self._kwargs = kwargs

    def __radd__(self, other):
        """
        Add limits to ggplot object
        """
        thismodule = sys.modules[__name__]
        for ae, value in self._kwargs.items():
            try:
                klass = getattr(thismodule, f"{ae}lim")
            except AttributeError as e:
                msg = "Cannot change limits for '{}'"
                raise PlotnineError(msg) from e

            other += klass(value)

        return other


def expand_limits(**kwargs: Any) -> geom_blank:
    """
    Expand the limits any aesthetic using data

    Parameters
    ----------
    kwargs : dict | dataframe
        Data to use in expanding the limits.
        The keys should be aesthetic names
        e.g. *x*, *y*, *colour*, ...
    """

    mapping = aes()
    for ae in set(kwargs) & ALL_AESTHETICS:
        mapping[ae] = ae

    return geom_blank(
        data=GeneratedData(kwargs), mapping=mapping, inherit_aes=False
    )
