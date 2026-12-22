from __future__ import annotations

import typing
from contextlib import suppress

from .._utils import frame, match
from ..exceptions import PlotnineError
from ..iapi import labels_view, layout_details, pos_scales

if typing.TYPE_CHECKING:
    from matplotlib.axes import Axes

    from plotnine import ggplot
    from plotnine._utils.frame import DataFrame
    from plotnine.coords.coord import coord
    from plotnine.facets.facet import facet
    from plotnine.iapi import panel_view
    from plotnine.layer import Layers
    from plotnine.scales.scales import Scales


class Layout:
    """
    Layout of entire plot
    """

    # facet
    facet: facet

    # coordinate system
    coord: coord

    # A dataframe with the layout information of the plot
    layout: DataFrame

    # List of x scales
    panel_scales_x: Scales

    # List of y scales
    panel_scales_y: Scales

    # Range & breaks information for each panel
    panel_params: list[panel_view]

    axs: list[Axes]  # MPL axes

    def setup(self, layers: Layers, plot: ggplot):
        """
        Create a layout for the panels

        The layout is a dataframe that stores all the
        structural information about the panels that will
        make up the plot. The actual layout depends on
        the type of facet.

        This method ensures that each layer has a copy of the
        data it needs in `layer.data`. That data is also has
        column `PANEL` that indicates the panel onto which each
        data row/item will be plotted.
        """
        data = [frame.to_frame(l.data) for l in layers]

        # setup facets
        self.facet = plot.facet
        self.facet.setup_params(data)
        data = self.facet.setup_data(data)

        # setup coords
        self.coord = plot.coordinates
        self.coord.setup_params(data)
        data = self.coord.setup_data(data)

        # Generate panel layout
        data = self.facet.setup_data(data)
        self.layout = frame.to_frame(
            self.facet.compute_layout(data, plot.scales)
        )
        self.layout = frame.to_frame(self.coord.setup_layout(self.layout))
        self.check_layout()

        # Map the data to the panels
        try:
            for layer, ldata in zip(layers, data):
                self.facet._layer_categories = layer.categories
                layer.data = frame.to_frame(self.facet.map(ldata, self.layout))
        finally:
            self.facet._layer_categories = None

    def train_position(self, layers: Layers, scales: Scales):
        """
        Create all the required x & y panel_scales

        And set the ranges for each scale according to the data

        Notes
        -----
        The number of x or y scales depends on the facetting,
        particularly the scales parameter. e.g if `scales="free"`{.py}
        then each panel will have separate x and y scales, and
        if `scales="fixed"`{.py} then all panels will share an x
        scale and a y scale.
        """
        layout = self.layout
        if not hasattr(self, "panel_scales_x") and scales.x:
            result = self.facet.init_scales(layout, scales.x, None)
            self.panel_scales_x = result.x

        if not hasattr(self, "panel_scales_y") and scales.y:
            result = self.facet.init_scales(layout, None, scales.y)
            self.panel_scales_y = result.y

        self.facet.train_position_scales(self, layers)

    def map_position(self, layers: Layers):
        """
        Map x & y (position) aesthetics onto the scales.

        e.g If the x scale is scale_x_log10, after this
        function all x, xmax, xmin, ... columns in data
        will be mapped onto log10 scale (log10 transformed).
        The real mapping is handled by the scale.map
        """
        _layout = self.layout
        layout_panels = _layout["PANEL"].to_list()

        for layer in layers:
            data = layer.data
            columns = set(frame.to_frame(data).columns)
            asis = layer.asis
            match_id = match(frame.as_numpy(data["PANEL"]), layout_panels)
            if self.panel_scales_x:
                x_vars = list(
                    (set(self.panel_scales_x[0].aesthetics) & columns) - asis
                )
                SCALE_X = _layout["SCALE_X"].to_numpy()[match_id].tolist()
                data = self.panel_scales_x.map(
                    data, x_vars, SCALE_X, layer.categories
                )
                for ae in x_vars:
                    layer.categories.pop(ae, None)

            if self.panel_scales_y:
                y_vars = list(
                    (set(self.panel_scales_y[0].aesthetics) & columns) - asis
                )
                SCALE_Y = _layout["SCALE_Y"].to_numpy()[match_id].tolist()
                data = self.panel_scales_y.map(
                    data, y_vars, SCALE_Y, layer.categories
                )
                for ae in y_vars:
                    layer.categories.pop(ae, None)

            layer.data = data

    def get_scales(self, i: int) -> pos_scales:
        """
        Return x & y scales for panel i

        Parameters
        ----------
        i : int
          Panel id

        Returns
        -------
        scales : types.SimpleNamespace
          Class attributes *x* for the x scale and *y*
          for the y scale of the panel

        """
        pos = self.layout["PANEL"].to_list().index(i)

        idx = self.layout["SCALE_X"].item(pos)
        xsc = self.panel_scales_x[idx - 1]

        idx = self.layout["SCALE_Y"].item(pos)
        ysc = self.panel_scales_y[idx - 1]

        return pos_scales(x=xsc, y=ysc)

    def reset_position_scales(self):
        """
        Reset x and y scales
        """
        if not self.facet.shrink:
            return

        with suppress(AttributeError):
            self.panel_scales_x.reset()

        with suppress(AttributeError):
            self.panel_scales_y.reset()

    def setup_panel_params(self, coord: coord):
        """
        Calculate the x & y range & breaks information for each panel

        Parameters
        ----------
        coord : coord
            Coordinate
        """
        if not self.panel_scales_x:
            raise PlotnineError("Missing an x scale")

        if not self.panel_scales_y:
            raise PlotnineError("Missing a y scale")

        self.panel_params = []
        scale_x = self.layout["SCALE_X"].to_list()
        scale_y = self.layout["SCALE_Y"].to_list()
        for i, j in zip(scale_x, scale_y):
            i, j = i - 1, j - 1
            params = coord.setup_panel_params(
                self.panel_scales_x[i], self.panel_scales_y[j]
            )
            self.panel_params.append(params)

    def finish_data(self, layers: Layers):
        """
        Modify data before it is drawn out by the geom

        Parameters
        ----------
        layers : list
            List of layers
        """
        for layer in layers:
            layer.data = self.facet.finish_data(layer.data, self)

    def check_layout(self):
        required = {"PANEL", "SCALE_X", "SCALE_Y"}
        if not required.issubset(self.layout.columns):
            raise PlotnineError(
                "Facet layout has bad format. It must contain "
                f"the columns '{required}'"
            )

    def xlabel(self, labels: labels_view) -> str:
        """
        Determine x-axis label

        Parameters
        ----------
        labels : labels_view
            Labels as specified by the user through the `labs` or
            `xlab` calls.

        Returns
        -------
        out : str
            x-axis label
        """
        if self.panel_scales_x[0].name is not None:
            return self.panel_scales_x[0].name
        elif labels.x is not None:
            return labels.x
        return ""

    def ylabel(self, labels: labels_view) -> str:
        """
        Determine y-axis label

        Parameters
        ----------
        labels : labels_view
            Labels as specified by the user through the `labs` or
            `ylab` calls.

        Returns
        -------
        out : str
            y-axis label
        """
        if self.panel_scales_y[0].name is not None:
            return self.panel_scales_y[0].name
        elif labels.y is not None:
            return labels.y
        return ""

    def set_xy_labels(self, labels: labels_view) -> labels_view:
        """
        Determine x & y axis labels

        Parameters
        ----------
        labels : labels_view
            Labels as specified by the user through the `labs` or
            `ylab` calls.

        Returns
        -------
        out : labels_view
            Modified labels
        """
        labels.x = self.xlabel(labels)
        labels.y = self.ylabel(labels)
        return labels

    def get_details(self) -> list[layout_details]:
        columns = [
            "PANEL",
            "ROW",
            "COL",
            "SCALE_X",
            "SCALE_Y",
            "AXIS_X",
            "AXIS_Y",
            "AXIS_X_SEC",
            "AXIS_Y_SEC",
        ]
        vcols = sorted(set(self.layout.columns) - set(columns))
        lst = []
        nrow = self.layout["ROW"].max()
        ncol = self.layout["COL"].max()
        for pidx, row in enumerate(self.layout.iter_rows(named=True)):
            ld = layout_details(
                panel_index=pidx,
                nrow=nrow,
                ncol=ncol,
                variables={name: row[name] for name in vcols},
                **{str.lower(k): row[k] for k in columns},
            )
            lst.append(ld)
        return lst
