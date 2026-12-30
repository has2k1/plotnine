from __future__ import annotations

import typing

import narwhals as nw
import numpy as np

from .. import _frame as frame
from .._utils import add_margins, cross_join, join_keys, match, ninteraction
from ..exceptions import PlotnineError
from .facet import (
    add_missing_facets,
    combine_vars,
    eval_facet_vars,
    facet,
    facet_ranks,
    layout_null,
)
from .strips import Strips, strip

if typing.TYPE_CHECKING:
    from collections.abc import Sequence
    from typing import Literal

    from matplotlib.axes import Axes

    from plotnine._frame import DataFrame
    from plotnine.iapi import layout_details
    from plotnine.mapping._eval_environment import Categories
    from plotnine.typing import FacetSpaceRatios

    from ..scales.scales import Scales


class facet_grid(facet):
    """
    Wrap 1D Panels onto 2D surface

    Parameters
    ----------
    rows :
        Variable expressions along the rows of the facets/panels.
        Each expression is evaluated within the context of the dataframe.
    cols :
        Variable expressions along the columns of the facets/panels.
        Each expression is evaluated within the context of the dataframe.
    margins :
        variable names to compute margins for.
        True will compute all possible margins.
    space :
        Control the size of the  `x` or `y` sides of the panels.
        The size also depends to the `scales` parameter.

        If a string, it should be one of
        `['fixed', 'free', 'free_x', 'free_y']`{.py}.

        If a `dict`, it indicates the relative facet size ratios such as:

        ```python
        {"x": [1, 2], "y": [3, 1, 1]}
        ```

        This means that in the horizontal direction, the second panel
        will be twice the length of the first. In the vertical direction
        the top facet will be the 3 times longer then the second and
        third facets.

        Note that the number of dimensions in the list must equal the
        number of facets that will be produced.
    shrink :
        Whether to shrink the scales to the output of the
        statistics instead of the raw data.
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
    """

    def __init__(
        self,
        rows: str | Sequence[str] | None = None,
        cols: str | Sequence[str] | None = None,
        *,
        margins: bool | Sequence[str] = False,
        scales: Literal["fixed", "free", "free_x", "free_y"] = "fixed",
        space: (
            Literal["fixed", "free", "free_x", "free_y"] | FacetSpaceRatios
        ) = "fixed",
        shrink: bool = True,
        labeller: Literal[
            "label_value", "label_both", "label_context"
        ] = "label_value",
        as_table: bool = True,
        drop: bool = True,
    ):
        facet.__init__(
            self,
            scales=scales,
            shrink=shrink,
            labeller=labeller,
            as_table=as_table,
            drop=drop,
        )
        self.rows, self.cols = parse_grid_rows_cols(rows, cols)
        self.space = space
        self.margins = margins

    def _make_gridspec(self):
        """
        Create gridspec for the panels
        """
        from plotnine._mpl.gridspec import p9GridSpec

        layout = self.layout
        space = self.space
        ratios = {}

        def first_panels(col: str) -> list[int]:
            # The position of first panel in each row/column
            _layout = layout.layout.with_row_index("__i__")
            return (
                frame.sort(_layout, col)
                .unique(col, keep="first", maintain_order=True)["__i__"]
                .to_list()
            )

        # Calculate the width (x) & height (y) ratios for space=free[xy]
        if isinstance(space, str):
            if space in {"free", "free_x"}:
                panel_views = [
                    layout.panel_params[i] for i in first_panels("COL")
                ]
                ratios["width_ratios"] = [
                    np.ptp(pv.x.range) for pv in panel_views
                ]

            if space in {"free", "free_y"}:
                panel_views = [
                    layout.panel_params[i] for i in first_panels("ROW")
                ]
                ratios["height_ratios"] = [
                    np.ptp(pv.y.range) for pv in panel_views
                ]

        if isinstance(self.space, dict):
            if len(self.space["x"]) != self.ncol:
                raise ValueError(
                    "The number of x-ratios for the facet space sizes "
                    "should match the number of columns."
                )

            if len(self.space["y"]) != self.nrow:
                raise ValueError(
                    "The number of y-ratios for the facet space sizes "
                    "should match the number of rows."
                )

            ratios["width_ratios"] = self.space.get("x")
            ratios["height_ratios"] = self.space.get("y")

        return p9GridSpec(
            self.nrow,
            self.ncol,
            self.figure,
            nest_into=self.plot._gridspec[0],
            **ratios,
        )

    def compute_layout(
        self,
        data: list[DataFrame],
        scales: Scales,
    ) -> DataFrame:
        if not self.rows and not self.cols:
            self.nrow, self.ncol = 1, 1
            return layout_null(data[0].implementation)

        categories: dict[str, Categories] = {}
        base_rows = combine_vars(
            data,
            self.environment,
            self.rows,
            drop=self.drop,
            categories=categories,
        )

        if not self.as_table:
            # Reverse the order of the rows
            base_rows = frame.take(base_rows, np.arange(len(base_rows))[::-1])
        base_cols = combine_vars(
            data,
            self.environment,
            self.cols,
            drop=self.drop,
            categories=categories,
        )

        base = cross_join(base_rows, base_cols)

        if self.margins:
            base = add_margins(base, (self.rows, self.cols), self.margins)
            base = base.unique(maintain_order=True)

        n = len(base)
        ranks = facet_ranks(base, categories)
        panel = ninteraction(ranks, drop=True)
        rows = (
            ninteraction(ranks.select(self.rows), drop=True)
            if self.rows
            else 1
        )
        cols = (
            ninteraction(ranks.select(self.cols), drop=True)
            if self.cols
            else 1
        )

        layout = frame.new(
            {"PANEL": panel, "ROW": rows, "COL": cols},
            backend=base.implementation,
            n=n,
        )
        layout = frame.sort(
            nw.concat([layout, base], how="horizontal"), "PANEL"
        )

        # Relax constraints, if necessary
        row, col = nw.col("ROW"), nw.col("COL")
        x_side, y_side = scales.axis_positions
        if x_side == "top":
            axis_x, axis_x_sec = row == row.min(), row == row.max()
        else:
            axis_x, axis_x_sec = row == row.max(), row == row.min()
        if y_side == "right":
            axis_y, axis_y_sec = col == col.max(), col == col.min()
        else:
            axis_y, axis_y_sec = col == col.min(), col == col.max()

        layout = frame.assign(
            layout,
            SCALE_X=col if self.free["x"] else 1,
            SCALE_Y=row if self.free["y"] else 1,
            AXIS_X=axis_x,
            AXIS_X_SEC=axis_x_sec,
            AXIS_Y=axis_y,
            AXIS_Y_SEC=axis_y_sec,
        )

        self.nrow = int(layout["ROW"].max())
        self.ncol = int(layout["COL"].max())
        return layout

    def map(self, data: DataFrame, layout: DataFrame) -> DataFrame:
        if not len(data):
            return frame.assign(
                data,
                PANEL=frame.series(
                    [], backend=data.implementation, dtype=nw.Int64
                ),
            )

        vars = (*self.rows, *self.cols)
        margin_vars: tuple[list[str], list[str]] = (
            [c for c in self.rows if c in data.columns],
            [c for c in self.cols if c in data.columns],
        )
        data = add_margins(
            data, margin_vars, self.margins, self._layer_categories
        )

        facet_vals = eval_facet_vars(data, vars, self.environment)
        partial = len(facet_vals.columns) < len(vars)
        data, facet_vals = add_missing_facets(data, layout, vars, facet_vals)

        # assign each point to a panel
        if len(facet_vals) and len(facet_vals.columns):
            keys = join_keys(
                facet_vals, frame.to_backend(layout, data.implementation), vars
            )
            panel = match(keys["x"], keys["y"], start=1)
            if partial and self.margins:
                # Expanding missing facets can pair an outer margin with
                # an inner level that has no panel in the grid.
                valid = np.flatnonzero(panel > 0)
                data = frame.take(data, valid)
                panel = panel[valid]
        else:
            # Special case of no facetting
            panel = 1

        return frame.assign(data, PANEL=panel)

    def make_strips(self, layout_info: layout_details, ax: Axes) -> Strips:
        lst = []
        if layout_info.is_top and self.cols:
            s = strip(self.cols, layout_info, self, ax, "top")
            lst.append(s)
        if layout_info.is_right and self.rows:
            s = strip(self.rows, layout_info, self, ax, "right")
            lst.append(s)
        return Strips(lst)


def parse_grid_rows_cols(
    rows: str | Sequence[str] | None = None,
    cols: str | Sequence[str] | None = None,
) -> tuple[list[str], list[str]]:
    """
    Return the rows & cols that make up the grid
    """
    if cols is None and isinstance(rows, str):  # formula
        return parse_grid_facets_old(rows)

    if cols is None:
        cols = []
    elif isinstance(cols, str):
        cols = [cols]

    if rows is None:
        rows = []
    elif isinstance(rows, str):
        rows = [rows]

    return list(rows), list(cols)


def parse_grid_facets_old(
    facets: str | tuple[str | Sequence[str], str | Sequence[str]],
) -> tuple[list[str], list[str]]:
    """
    Return two lists of facetting variables, for the rows & columns

    This parse the old & silently deprecated style.
    """
    valid_seqs = [
        "(var1,)",
        "('var1', '.')",
        "('var1', 'var2')",
        "('.', 'var1')",
        "((var1, var2), (var3, var4))",
    ]
    error_msg_s = (
        f"Valid sequences for specifying 'facets' look like {valid_seqs}"
    )

    valid_forms = [
        "var1",
        "var1 ~ .",
        "var1 ~ var2",
        ". ~ var1",
        "var1 + var2 ~ var3 + var4",
        ". ~ func(var1) + func(var2)",
        ". ~ func(var1+var3) + func(var2)",
    ] + valid_seqs
    error_msg_f = f"Valid formula for 'facet_grid' look like {valid_forms}"

    if not isinstance(facets, str):
        if len(facets) == 1:
            rows = ensure_list_spec(facets[0])
            cols = []
        elif len(facets) == 2:
            rows = ensure_list_spec(facets[0])
            cols = ensure_list_spec(facets[1])
        else:
            raise PlotnineError(error_msg_s)
        return list(rows), list(cols)

    if "~" not in facets:
        rows = ensure_list_spec(facets)
        return list(rows), []

    # Example of allowed formulae
    # "c ~ a + b'
    # '. ~ func(a) + func(b)'
    # 'func(c) ~ func(a+1) + func(b+2)'
    try:
        lhs, rhs = facets.split("~")
    except ValueError as e:
        raise PlotnineError(error_msg_f) from e
    else:
        lhs = lhs.strip()
        rhs = rhs.strip()

    rows = ensure_list_spec(lhs)
    cols = ensure_list_spec(rhs)
    return list(rows), list(cols)


def ensure_list_spec(term: Sequence[str] | str) -> Sequence[str]:
    """
    Convert a str specification to a list spec

    e.g.
    'a' -> ['a']
    'a + b' -> ['a', 'b']
    '.' -> []
    '' -> []
    """
    if isinstance(term, str):
        splitter = " + " if " + " in term else "+"
        if term in [".", ""]:
            return []
        return [var.strip() for var in term.split(splitter)]
    else:
        return term
