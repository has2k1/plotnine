from __future__ import annotations

from collections.abc import Sequence
from copy import deepcopy
from functools import cached_property
from typing import TYPE_CHECKING, Any

from ._deprecated import convert_deprecated_aes
from ._labels import make_labels
from .evaluation import stage

if TYPE_CHECKING:
    from typing import Protocol, TypeVar

    from plotnine.iapi import labels_view

    class ColorOrColour(Protocol):
        color: Any
        colour: Any

    THasAesNames = TypeVar(
        "THasAesNames",
        bound=Sequence[str] | dict[str, Any] | ColorOrColour,
    )

__all__ = ("aes",)

X_AESTHETICS = {"x", "xmin", "xmax", "xend", "xintercept"}
Y_AESTHETICS = {"y", "ymin", "ymax", "yend", "yintercept"}

# Counterparts for transposing every position aesthetic between dimensions.
# Bounds, endpoints, and intercepts must move with `x` and `y`.
TRANSPOSED_POSITION_AESTHETICS = {
    **{aes: f"y{aes[1:]}" for aes in X_AESTHETICS},
    **{aes: f"x{aes[1:]}" for aes in Y_AESTHETICS},
}

ALL_AESTHETICS = {
    "alpha",
    "angle",
    "color",
    "colour",
    "fill",
    "group",
    "hatch",
    "intercept",
    "label",
    "lineheight",
    "linetype",
    "lower",
    "middle",
    "radius",
    "sample",
    "shape",
    "size",
    "slope",
    "stroke",
    "subgroup",
    "upper",
    "weight",
    *X_AESTHETICS,
    *Y_AESTHETICS,
}

POSITION_AESTHETICS = X_AESTHETICS | Y_AESTHETICS

SCALED_AESTHETICS = {
    "x",
    "y",
    "alpha",
    "color",
    "colour",
    "fill",
    "hatch",
    "linetype",
    "shape",
    "size",
    "stroke",
}


class aes(dict[str, Any]):
    """
    Mappings from data to plot aesthetics

    Parameters
    ----------
    x :
        Mapping for the horizontal position.
    y :
        Mapping for the vertical position.
    **kwargs :
        Other aesthetic mappings.

    Notes
    -----
    Only the **x** and **y** aesthetic mappings can be specified as
    positional arguments. All the rest must be keyword arguments.

    Each mapping accepts the following values.

    - **str**

      ```python
       import pandas as pd
       import numpy as np

       arr = [11, 12, 13]
       df = pd.DataFrame({
           "alpha": [1, 2, 3],
           "beta": [1, 2, 3],
           "gam ma": [1, 2, 3]
       })

       # Refer to a column in a dataframe
       ggplot(df, aes(x="alpha", y="beta"))
       ```

    - **array_like**

      ```python
      # A variable
      ggplot(df, aes(x="alpha", y=arr))

      # or an inplace list
      ggplot(df, aes(x="alpha", y=[4, 5, 6]))
      ```

      When you pass a pandas `Series` directly to `aes()`, plotnine
      matches its values to rows by position. To match by index label,
      align the Series with the dataframe first.

      ```python
      series = pd.Series([5, 6, 7], index=[1, 2, 0])
      ggplot(df, aes(x="alpha", y=series))                    # 5, 6, 7
      ggplot(df, aes(x="alpha", y=series.reindex(df.index)))  # 7, 5, 6
      ```

    - **scalar**

      ```python
      # A scalar value/variable
      ggplot(df, aes(x="alpha", y=4))

      # The above statement is equivalent to
      ggplot(df, aes(x="alpha", y=[4, 4, 4]))
      ```

    - **Narwhals expression**

      ```python
      import narwhals as nw

      ggplot(df, aes(x="alpha", y=nw.col("beta") * 2))
      ggplot(df, aes(x="alpha", y=nw.col("beta").cum_sum()))
      ```

      A [Narwhals expression](https://narwhals-dev.github.io/narwhals/api-reference/expr/)
      works with any dataframe library that Narwhals supports,
      including pandas and Polars.

    - **String expression**

      ```python
      ggplot(df, aes(x="alpha", y="2*beta"))
      ggplot(df, aes(x="alpha", y="np.sin(beta)"))
      # Only for pandas dataframes, which have an index
      ggplot(df, aes(x="df.index", y="beta"))

      # If `count` is an aesthetic calculated by a stat
      ggplot(df, aes(x="alpha", y=after_stat("count")))
      ggplot(df, aes(x="alpha", y=after_stat("count/np.max(count)")))
      ```

      Expressions can refer to dataframe columns, variables in the
      namespace and aesthetics calculated by the stat. Column names
      take precedence over variables. Within a Python expression,
      column names must be valid Python identifiers.

      In `aes(y="f(x + 1)")`, plotnine adds one to each value of
      `x` and calls `f` once each time it evaluates the mapping.
      With pandas or Polars data, `f` receives a `Series` from that
      library. With a PyArrow table, it receives a `ChunkedArray`.
      If `f` raises an exception, plotnine passes it on without
      retrying the call.

      Use `aes(y="f(np.asarray(x))")` if `f` needs a NumPy array.
      You can also use native column methods, such as
      `aes(label="name.str.upper()")` with pandas.

      You can map a column with spaces in its name directly.

      ```python
      # "gam ma" is a column in the dataframe
      ggplot(df, aes(x="df.index", y="gam ma"))
      ```

      Using that name inside a Python expression raises an error.

      ```python
      # "gam ma" is not a valid Python identifier
      ggplot(df, aes(x="df.index", y="np.sin(gam ma)"))
      ```

    `aes` has 3 internal functions that you can use in your expressions
    when transforming the variables.

      1. [](:func:`~plotnine.mapping._eval_environment.factor`)
      1. [](:func:`~plotnine.mapping._eval_environment.reorder`)
      1. [](:func:`~plotnine.I`)

    **The group aesthetic**

    `group` is a special aesthetic that the user can *map* to.
    It is used to group the plotted items. If not specified, it
    is automatically computed and in most cases the computed
    groups are sufficient. However, there may be cases were it is
    handy to map to it.

    See Also
    --------
    plotnine.after_stat : For how to map aesthetics to variable
        calculated by the stat
    plotnine.after_scale : For how to alter aesthetics after the
        data has been mapped by the scale.
    plotnine.stage : For how to map to evaluate the mapping to
        aesthetics at more than one stage of the plot building pipeline.
    """

    def __init__(self, x: Any = None, y: Any = None, **kwargs: Any) -> None:
        xy_kwargs = {k: v for k, v in [("x", x), ("y", y)] if v is not None}
        kwargs = {**xy_kwargs, **rename_aesthetics(kwargs)}
        convert_deprecated_aes(kwargs)
        self.update(kwargs)

    def __repr__(self):
        items = ", ".join([f"{k}={v!r}" for k, v in self.items()])
        return f"aes({items})"

    def __iter__(self):
        return iter(self.keys())

    @cached_property
    def _starting(self) -> dict[str, Any]:
        """
        Return the subset of aesthetics mapped from the layer data

        The mapping is a dict of the form ``{name: expr}``, i.e the
        stage class has been peeled off.
        """
        d = {}
        for name, value in self.items():
            if not isinstance(value, stage):
                d[name] = value
            elif isinstance(value, stage) and value.start is not None:
                d[name] = value.start

        return d

    @cached_property
    def _calculated(self) -> dict[str, Any]:
        """
        Return only the aesthetics mapped to calculated statistics

        The mapping is a dict of the form ``{name: expr}``, i.e the
        stage class has been peeled off.
        """
        d = {}
        for name, value in self.items():
            if isinstance(value, stage) and value.after_stat is not None:
                d[name] = value.after_stat

        return d

    @cached_property
    def _scaled(self) -> dict[str, Any]:
        """
        Return only the aesthetics mapped to after scaling

        The mapping is a dict of the form ``{name: expr}``, i.e the
        stage class has been peeled off.
        """
        d = {}
        for name, value in self.items():
            if isinstance(value, stage) and value.after_scale is not None:
                d[name] = value.after_scale

        return d

    def __deepcopy__(self, memo):
        """
        Deep copy without copying the environment
        """
        cls = self.__class__
        result = cls.__new__(cls)
        memo[id(self)] = result

        # Just copy the keys and point to the env
        for key, item in self.items():
            result[key] = deepcopy(item, memo)

        return result

    def __radd__(self, other):
        """
        Add aesthetic mappings to ggplot
        """
        self = deepcopy(self)
        other.mapping.update(self)
        return other

    @property
    def labels(self) -> labels_view:
        """
        The labels for this mapping
        """
        return make_labels(self)

    def copy(self):
        return aes(**self)

    def inherit(self, other: dict[str, Any] | aes) -> aes:
        """
        Create a  mapping that inherits aesthetics in other

        Parameters
        ----------
        other: aes | dict[str, Any]
            Default aesthetics

        Returns
        -------
        new : aes
            Aesthetic mapping
        """
        new = self.copy()
        for k in other:
            if k not in self:
                new[k] = other[k]
        return new


def rename_aesthetics(obj: THasAesNames) -> THasAesNames:
    """
    Rename aesthetics in obj

    Parameters
    ----------
    obj :
        Object that contains aesthetics names

    Returns
    -------
    :
        Object that contains aesthetics names
    """
    if isinstance(obj, dict):
        for name in tuple(obj.keys()):
            new_name = name.replace("colour", "color")
            if name != new_name:
                obj[new_name] = obj.pop(name)
    elif isinstance(obj, Sequence):
        T = type(obj)
        return T(s.replace("colour", "color") for s in obj)  # pyright: ignore
    elif obj.color is None and obj.colour is not None:
        obj.color, obj.colour = obj.colour, None

    return obj


def aes_to_scale(var: str) -> str:
    """
    Return the scale name for an aesthetic

    Parameters
    ----------
    var :
        Aesthetic name.

    Returns
    -------
    :
        Position aesthetics share the `x` or `y` scale. Other scales
        take the name of the aesthetic.
    """
    if var in X_AESTHETICS:
        return "x"
    if var in Y_AESTHETICS:
        return "y"
    return var


def is_position_aes(vars_: Sequence[str]) -> bool:
    """
    Check whether all aesthetics describe positions

    Parameters
    ----------
    vars_ :
        Aesthetic names associated with a scale.
    """
    return all(v in POSITION_AESTHETICS for v in vars_)
