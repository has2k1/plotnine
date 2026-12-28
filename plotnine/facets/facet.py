from __future__ import annotations

import itertools
import types
import typing
from copy import copy, deepcopy

import narwhals as nw
import numpy as np

from .. import _frame as frame
from .._mpl.axes import p9Axes
from .._utils import cross_join, match
from ..exceptions import PlotnineError
from ..mapping._eval_environment import Categorical, Categories
from ..mapping._expression import eval_string
from ..mapping.evaluation import EVAL_ENVIRONMENT
from ..scales.scales import Scales
from .strips import Strips

if typing.TYPE_CHECKING:
    from collections.abc import Sequence
    from typing import Any, Literal

    from matplotlib.axes import Axes
    from matplotlib.figure import Figure
    from narwhals import Implementation

    from plotnine import ggplot, theme
    from plotnine._frame import DataFrame
    from plotnine._mpl.gridspec import p9GridSpec
    from plotnine.coords.coord import coord
    from plotnine.facets.labelling import CanBeStripLabellingFunc
    from plotnine.facets.layout import Layout
    from plotnine.iapi import layout_details
    from plotnine.layer import Layers
    from plotnine.mapping import Environment
    from plotnine.scales.scale import scale


class facet:
    """
    Base class for all facets

    Parameters
    ----------
    scales :
        Whether `x` or `y` scales should be allowed (free)
        to vary according to the data on each of the panel.
    shrink :
        Whether to shrink the scales to the output of the
        statistics instead of the raw data. Default is `True`.
    labeller :
        How to label the facets. A string value if it should be
        one of `["label_value", "label_both", "label_context"]`{.py}.
    as_table :
        If `True`, the facets are laid out like a table with
        the highest values at the bottom-right. If `False`
        the facets are laid out like a plot with the highest
        value a the top-right
    drop :
        If `True`, all factor levels not used in the data
        will automatically be dropped. If `False`, all
        factor levels will be shown, regardless of whether
        or not they appear in the data.
    dir :
        Direction in which to layout the panels. `h` for
        horizontal and `v` for vertical.
    """

    # number of columns
    ncol: int

    # number of rows
    nrow: int

    as_table = True
    drop = True
    shrink = True

    # Which axis scales are free
    free: dict[Literal["x", "y"], bool]

    # A dict of parameters created depending on the data
    # (Intended for extensions)
    params: dict[str, Any]

    # Theme object, automatically updated before drawing the plot
    theme: theme

    # Figure object on which the facet panels are created
    figure: Figure

    # coord object, automatically updated before drawing the plot
    coordinates: coord

    # layout object, automatically updated before drawing the plot
    layout: Layout

    # Axes
    axs: list[Axes]

    # ggplot object that the facet belongs to
    plot: ggplot

    # Facet strips
    strips: Strips

    # The plot environment
    environment: Environment

    # Original keys of columns converted while mapping the current layer.
    _layer_categories: dict[str, Categories] | None = None

    def __init__(
        self,
        scales: Literal["fixed", "free", "free_x", "free_y"] = "fixed",
        shrink: bool = True,
        labeller: CanBeStripLabellingFunc = "label_value",
        as_table: bool = True,
        drop: bool = True,
        dir: Literal["h", "v"] = "h",
    ):
        from .labelling import as_labeller

        self.shrink = shrink
        self.labeller = as_labeller(labeller)
        self.as_table = as_table
        self.drop = drop
        self.dir = dir
        allowed_scales = ["fixed", "free", "free_x", "free_y"]
        if scales not in allowed_scales:
            raise ValueError(
                f"Argument `scales` must be one of {allowed_scales}."
            )
        self.free = {
            "x": scales in ("free_x", "free"),
            "y": scales in ("free_y", "free"),
        }

    def __radd__(self, other: ggplot) -> ggplot:
        """
        Add facet to ggplot object
        """
        other.facet = copy(self)
        other.facet.environment = other.environment
        return other

    def setup(self, plot: ggplot):
        self.plot = plot
        self.layout = plot.built.layout
        self.figure = plot.figure

        if plot._figure_state.axs is not None:
            # Axes already laid out (e.g. an animation frame adopting
            # the first plot's panels); reuse them.
            assert plot._figure_state.sub_gridspec is not None
            gs, self.axs = (
                plot._figure_state.sub_gridspec,
                plot._figure_state.axs,
            )
        else:
            gs, self.axs = self._make_axes()

        self.coordinates = plot.coordinates
        self.theme = plot.theme
        self.layout.axs = self.axs
        self.strips = Strips.from_facet(self)
        return gs, self.axs

    def setup_data(self, data: list[DataFrame]) -> list[DataFrame]:
        """
        Allow the facet to manipulate the data

        Parameters
        ----------
        data :
            Data for each of the layers

        Returns
        -------
        :
            Data for each of the layers

        Notes
        -----
        This method will be called after [](`~plotnine.facet.setup_params`),
        therefore the `params` property will be set.
        """
        return data

    def setup_params(self, data: list[DataFrame]) -> None:
        """
        Create facet parameters

        Parameters
        ----------
        data :
            Plot data and data for the layers
        """
        self.params = {}

    def init_scales(
        self,
        layout: DataFrame,
        x_scale: scale | None = None,
        y_scale: scale | None = None,
    ) -> types.SimpleNamespace:
        scales = types.SimpleNamespace()

        if x_scale is not None:
            n = layout["SCALE_X"].max()
            scales.x = Scales([x_scale.clone() for i in range(n)])

        if y_scale is not None:
            n = layout["SCALE_Y"].max()
            scales.y = Scales([y_scale.clone() for i in range(n)])

        return scales

    def map(self, data: DataFrame, layout: DataFrame) -> DataFrame:
        """
        Assign layer rows to panels

        Grid and wrap facets convert layout keys to the layer's
        backend for matching. When the layer lacks a facet variable,
        they repeat its rows for the missing combinations on that
        same backend.

        Parameters
        ----------
        data :
            Data for one layer.
        layout :
            Shared panel layout.

        Returns
        -------
        :
            Layer data with a `PANEL` column on the layer's backend.
        """
        msg = "{} should implement this method."
        raise NotImplementedError(msg.format(self.__class__.__name__))

    def compute_layout(
        self,
        data: list[DataFrame],
        scales: Scales,
    ) -> DataFrame:
        """
        Compute layout

        Parameters
        ----------
        data :
            Dataframe for a each layer
        scales :
            The plot's scales
        """
        msg = "{} should implement this method."
        raise NotImplementedError(msg.format(self.__class__.__name__))

    def finish_data(self, data: DataFrame, layout: Layout) -> DataFrame:
        """
        Modify data before it is drawn out by the geom

        The default is to return the data without modification.
        Subclasses should override this method as the require.

        Parameters
        ----------
        data :
            A single layer's data.
        layout :
            Layout

        Returns
        -------
        :
            Modified layer data
        """
        return data

    def train_position_scales(self, layout: Layout, layers: Layers) -> facet:
        """
        Compute ranges for the x and y scales
        """
        _layout = layout.layout
        panel_scales_x = layout.panel_scales_x
        panel_scales_y = layout.panel_scales_y
        layout_panels = _layout["PANEL"].to_list()
        layout_scale_x = _layout["SCALE_X"].to_numpy()
        layout_scale_y = _layout["SCALE_Y"].to_numpy()

        # loop over each layer, training x and y scales in turn
        for layer in layers:
            data = layer.data
            match_id = match(frame.to_numpy(data["PANEL"]), layout_panels)
            if panel_scales_x:
                panel_scales_x.train(
                    layer.evaluated,
                    panel_scales_x[0].aesthetics,
                    layout_scale_x[match_id],
                )

            if panel_scales_y:
                panel_scales_y.train(
                    layer.evaluated,
                    panel_scales_y[0].aesthetics,
                    layout_scale_y[match_id],
                )

        return self

    def make_strips(self, layout_info: layout_details, ax: Axes) -> Strips:
        """
        Create strips for the facet

        Parameters
        ----------
        layout_info :
            Layout information. Row from the layout table

        ax :
            Axes to label
        """
        return Strips()

    def __deepcopy__(self, memo: dict[Any, Any]) -> facet:
        """
        Deep copy without copying the dataframe and environment
        """
        cls = self.__class__
        result = cls.__new__(cls)
        memo[id(self)] = result
        old = self.__dict__
        new = result.__dict__

        # don't make a deepcopy of the figure & the axes
        shallow = {"axs", "first_ax", "last_ax"}
        for key, item in old.items():
            if key in shallow:
                new[key] = item
                memo[id(new[key])] = new[key]
            else:
                new[key] = deepcopy(item, memo)

        return result

    def _make_gridspec(self):
        """
        Create gridspec for the panels
        """
        from plotnine._mpl.gridspec import p9GridSpec

        return p9GridSpec(
            self.nrow, self.ncol, self.figure, nest_into=self.plot._gridspec[0]
        )

    def _make_axes(self) -> tuple[p9GridSpec, list[Axes]]:
        """
        Create and return subplot axes
        """
        num_panels = len(self.layout.layout)
        axsarr = np.empty((self.nrow, self.ncol), dtype=object)
        gs = self._make_gridspec()

        # Create axes
        projection = (
            p9Axes.name
            if self.plot.coordinates._projection is None
            else self.plot.coordinates._projection
        )
        it = itertools.product(range(self.nrow), range(self.ncol))
        for i, (row, col) in enumerate(it):
            axsarr[row, col] = self.figure.add_subplot(
                gs[i], projection=projection
            )

        # Rearrange axes
        # They are ordered to match the positions in the layout table
        if self.dir == "h":
            order: Literal["C", "F"] = "C"
            if not self.as_table:
                axsarr = axsarr[::-1]
        elif self.dir == "v":
            order = "F"
            if not self.as_table:
                axsarr = np.array([row[::-1] for row in axsarr])
        else:
            raise ValueError(f'Bad value `dir="{self.dir}"` for direction')

        axs = axsarr.ravel(order)

        # Delete unused axes
        for ax in axs[num_panels:]:
            self.figure.delaxes(ax)
        axs = axs[:num_panels]
        return gs, list(axs)

    def _aspect_ratio(self) -> float | None:
        """
        Return the aspect_ratio
        """
        aspect_ratio = self.theme.getp("aspect_ratio")
        if aspect_ratio == "auto":
            # If the panels have different limits the coordinates
            # cannot compute a common aspect ratio
            if not self.free["x"] and not self.free["y"]:
                aspect_ratio = self.coordinates.aspect(
                    self.layout.panel_params[0]
                )
            else:
                aspect_ratio = None

        return aspect_ratio


def combine_vars(
    data: list[DataFrame],
    environment: Environment,
    vars: Sequence[str],
    drop: bool = True,
    categories: dict[str, Categories] | None = None,
) -> DataFrame:
    """
    Combine facet values across layers for the shared panel layout

    Supply one dataframe per layer in plot order. Each layer evaluates
    its facet variables on its own backend. The combined columns use
    the first layer's backend, even if that layer lacks a facet variable.
    """
    data = [df for df in data if df is not None]
    backend = data[0].implementation
    if len(vars) == 0:
        return frame.new(backend=backend)

    if categories is None:
        categories = {}
    values = []
    for df in data:
        facets = eval_facet_vars(df, vars, environment, categories)
        values.append(frame.normalise_keys(frame.to_backend(facets, backend)))

    # Form the base data frame which contains all combinations
    # of facetting variables that appear in the data
    has_all = [len(x.columns) == len(vars) for x in values]
    if not any(has_all):
        raise PlotnineError(
            "At least one layer must contain all variables used for facetting"
        )
    base = frame.concat(
        [x.select(vars) for i, x in enumerate(values) if has_all[i]]
    )
    base = base.unique(maintain_order=True)

    if not drop:
        base = unique_combs(base, categories)

    # Systematically add on missing combinations
    for i, value in enumerate(values):
        if has_all[i] or len(value.columns) == 0:
            continue
        old = base.select([c for c in base.columns if c not in value.columns])
        new = value.select(
            [c for c in base.columns if c in value.columns]
        ).unique(maintain_order=True)

        if not drop:
            new = unique_combs(new, categories)

        base = frame.concat([base, cross_join(old, new)]).unique(
            maintain_order=True
        )

    if len(base) == 0:
        raise PlotnineError("Faceting variables must have at least one value")

    if not categories:
        return frame.sort(base, base.columns)

    ranks = facet_ranks(base, categories).with_row_index("__row__")
    order = frame.sort(ranks, base.columns)["__row__"]
    return frame.take(base, order.to_numpy())


def _facet_levels(s: nw.Series[Any], categories: Categories) -> list[Any]:
    """Include values contributed by layers without declared categories"""
    observed = s.drop_nulls().to_list()
    return list(dict.fromkeys([*categories.levels, *observed]))


def facet_ranks(df: DataFrame, categories: dict[str, Categories]) -> DataFrame:
    """Rank categorical facets for sorting and panel IDs"""
    ranks = {}
    for name in df.columns:
        if name in categories:
            levels = _facet_levels(df[name], categories[name])
            ranks[name] = match(
                df[name].to_list(), levels, nomatch=len(levels)
            )
    return frame.assign(df, **ranks)


def unique_combs(
    df: DataFrame, categories: dict[str, Categories]
) -> DataFrame:
    """
    Generate all possible combinations of the values in the columns
    """

    def _unique(s: nw.Series[Any]) -> list[Any]:
        if s.name in categories:
            levels = _facet_levels(s, categories[s.name])
            if s.null_count():
                levels.append(None)
            return levels
        return s.unique(maintain_order=True).to_list()

    levels = [_unique(df[col]) for col in df.columns]
    rows = list(itertools.product(*levels))
    return frame.new(
        {
            col: frame.series(
                [row[i] for row in rows],
                col,
                backend=df.implementation,
                dtype=df[col].dtype,
            )
            for i, col in enumerate(df.columns)
        },
        backend=df.implementation,
    )


def layout_null(backend: Implementation) -> DataFrame:
    """
    Layout Null
    """
    return frame.new(
        {
            "PANEL": [1],
            "ROW": 1,
            "COL": 1,
            "SCALE_X": 1,
            "SCALE_Y": 1,
            "AXIS_X": True,
            "AXIS_Y": True,
            "AXIS_X_SEC": True,
            "AXIS_Y_SEC": True,
        },
        backend=backend,
    )


def add_missing_facets(
    data: DataFrame,
    layout: DataFrame,
    vars: Sequence[str],
    facet_vals: DataFrame,
) -> tuple[DataFrame, DataFrame]:
    """
    Add missing facets
    """
    # When in a dataframe some layer does not have all
    # the facet variables, add the missing facet variables
    # and create new data where the points(duplicates) are
    # present in all the facets
    missing_facets = [v for v in vars if v not in facet_vals.columns]
    if missing_facets:
        to_add = frame.to_backend(
            layout.select(missing_facets).unique(maintain_order=True),
            data.implementation,
        )

        # a point for each facet, [0, 1, ..., n-1, 0, 1, ..., n-1, ...]
        data_rep = np.tile(np.arange(len(data)), len(to_add))
        # a facet for each point, [0, 0, 0, 1, 1, 1, ... n-1, n-1, n-1]
        facet_rep = np.repeat(np.arange(len(to_add)), len(data))

        data = frame.take(data, data_rep)
        to_add = frame.take(to_add, facet_rep)
        if len(facet_vals.columns):
            facet_vals = nw.concat(
                [frame.take(facet_vals, data_rep), to_add], how="horizontal"
            )
        else:
            facet_vals = to_add

    return data, facet_vals


def eval_facet_vars(
    data: DataFrame,
    vars: Sequence[str],
    env: Environment,
    categories: dict[str, Categories] | None = None,
) -> DataFrame:
    """
    Evaluate facet variables

    Parameters
    ----------
    data :
        Facet dataframe
    vars :
        Facet variables
    env :
        Plot environment
    categories :
        Collect the levels of each facet variable across layers.

    Returns
    -------
    :
        Facet values that correspond to the specified
        variables.
    """

    # To allow expressions in facet formula
    def I(value: Any) -> Any:
        return value

    env = env.with_outer_namespace({**EVAL_ENVIRONMENT, "I": I})
    facet_vals = {}

    for name in vars:
        if name in data.columns:
            # This is a limited solution. If a keyword is
            # part of an expression it will fail in the
            # else statement below
            res = data[name]
        elif str.isidentifier(name):
            # All other non-statements
            continue
        else:
            # Statements
            try:
                res = eval_string(name, data, env, name)
            except PlotnineError as e:
                if isinstance(e.__cause__, NameError):
                    continue
                raise
        if (cat := Categorical.make(res)) is not None:
            res = cat.values()
            if categories is not None:
                cats = cat.categories
                if name in categories:
                    previous = categories[name]
                    levels = tuple(
                        dict.fromkeys(previous.levels + cats.levels)
                    )
                    cats = Categories(levels, previous.ordered)
                categories[name] = cats
        facet_vals[name] = res

    if not facet_vals:
        return frame.new(backend=data.implementation)
    return frame.new(facet_vals, backend=data.implementation, n=len(data))
