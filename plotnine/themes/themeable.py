"""
Provide theamables, the elements of plot can be style with theme()

From the ggplot2 documentation the axis.title inherits from text.
What this means is that axis.title and text have the same elements
that may be themed, but the scope of what they apply to is different.
The scope of text covers all text in the plot, axis.title applies
only to the axis.title. In matplotlib terms this means that a theme
that covers text also has to cover axis.title.
"""

from __future__ import annotations

from collections.abc import Sequence
from contextlib import suppress
from typing import TYPE_CHECKING, Literal, TypeAlias
from warnings import warn

import numpy as np
from matplotlib.projections.polar import PolarAxes

from .._mpl.axes import axis_at
from .._utils import MARGIN_SIDE, has_alpha_channel, side_artists, to_rgba
from .._utils.registry import RegistryHierarchyMeta
from ..exceptions import PlotnineError, deprecated_themeable_name
from ..typing import Side
from .elements import element_blank
from .elements.element_base import element_base

if TYPE_CHECKING:
    from _collections_abc import dict_items, dict_values
    from collections.abc import Mapping
    from typing import Any

    from matplotlib.artist import Artist
    from matplotlib.axes import Axes
    from matplotlib.figure import Figure
    from matplotlib.typing import RcKeyType

    from plotnine import theme
    from plotnine.themes.targets import ThemeTargets
    from plotnine.typing import PolarSide


_ThemeElement: TypeAlias = (
    element_base | str | float | complex | tuple[float, float] | Sequence[Side]
)


class themeable(metaclass=RegistryHierarchyMeta):
    """
    Abstract class of things that can be themed.

    Every subclass of themeable is stored in a dict at
    [](`~plotnine.theme.themeables.themeable.register`) with the name
    of the subclass as the key.

    It is the base of a class hierarchy that uses inheritance in a
    non-traditional manner. In the textbook use of class inheritance,
    superclasses are general and subclasses are specializations. In some
    since the hierarchy used here is the opposite in that superclasses
    are more specific than subclasses.

    It is probably better to think if this hierarchy of leveraging
    Python's multiple inheritance to implement composition. For example
    the `axis_title` themeable is *composed of* the `x_axis_title` and the
    `y_axis_title`. We are just using multiple inheritance to specify
    this composition.

    A parent's effect is the combined effect of the leaves it composes:
    theming `axis_text_x` styles both `axis_text_x_top` and
    `axis_text_x_bottom`, and blanking it hides both. Each leaf adds its own
    contribution on top of its bases — hence the `super()` call in every
    `apply_*` / `blank_*` method — so a leaf that skips it applies alone and
    the rest of the composition is silently lost.

    When implementing a new themeable based on the ggplot2 documentation,
    it is important to keep this in mind and reverse the order of the
    "inherits from" in the documentation.

    For example, to implement,

    - `axis_title_x` - `x` axis label (element_text;
      inherits from `axis_title`)
    - `axis_title_y` - `y` axis label (element_text;
      inherits from `axis_title`)


    You would have this implementation:


    ```python
    class axis_title_x(themeable):
        ...

    class axis_title_y(themeable):
        ...

    class axis_title(axis_title_x, axis_title_y):
        ...
    ```

    If the superclasses fully implement the subclass, the body of the
    subclass should be "pass". Python(__mro__) will do the right thing.

    When a method does require implementation, call `super()`{.py}
    then add the themeable's implementation to the axes.

    Notes
    -----
    Most users should not create instances of class
    [](`~plotnine.themes.themeable.themeable`) or subclasses of it
    directly. Extension authors may define subclasses; they are registered
    by class name when their module is imported and can be used through
    [](`~plotnine.themes.theme.theme`) keyword arguments.
    """

    theme_element: _ThemeElement

    def __init__(self, theme_element: _ThemeElement) -> None:
        self.theme_element = theme_element
        if isinstance(theme_element, element_base):
            self._properties: dict[str, Any] = theme_element.properties
        else:
            # The specific themeable takes this value and
            # does stuff with rcParams or sets something
            # on some object attached to the axes/figure
            self._properties = {"value": theme_element}

    @staticmethod
    def from_class_name(name: str, theme_element: Any) -> themeable:
        """
        Create a themeable by name

        Parameters
        ----------
        name : str
            Class name
        theme_element : element object
            An element of the type required by the theme.
            For lines, text and rects it should be one of:
            [](`~plotnine.themes.element_line`),
            [](`~plotnine.themes.element_rect`),
            [](`~plotnine.themes.element_text`) or
            [](`~plotnine.themes.element_blank`)

        Returns
        -------
        out : plotnine.themes.themeable.themeable
        """
        msg = f"There no themeable element called: {name}"
        try:
            klass: type[themeable] = themeable._registry[name]
        except KeyError as e:
            raise PlotnineError(msg) from e

        if not issubclass(klass, themeable):
            raise PlotnineError(msg)

        return klass(theme_element)

    @classmethod
    def registry(cls) -> Mapping[str, Any]:
        return themeable._registry

    def is_blank(self) -> bool:
        """
        Return True if theme_element is made of element_blank
        """
        return isinstance(self.theme_element, element_blank)

    def merge(self, other: themeable) -> None:
        """
        Merge properties of other into self

        Raises
        ------
        ValueError
            If any of the properties are blank
        """
        if self.is_blank() or other.is_blank():
            raise ValueError("Cannot merge if there is a blank.")
        else:
            self._properties.update(other._properties)

    def __eq__(self, other: object) -> bool:
        "Mostly for unittesting."
        return other is self or (
            isinstance(other, type(self))
            and self._properties == other._properties
        )

    @property
    def rcParams(self) -> dict[RcKeyType, Any]:
        """
        Return themeables rcparams to an rcparam dict before plotting.

        Returns
        -------
        dict
            Dictionary of legal matplotlib parameters.

        This method should always call super(...).rcParams and
        update the dictionary that it returns with its own value, and
        return that dictionary.

        This method is called before plotting. It tends to be more
        useful for general themeables. Very specific themeables
        often cannot be be themed until they are created as a
        result of the plotting process.
        """
        return {}

    @property
    def properties(self) -> dict[str, Any]:
        """
        Return the properties of the themeable
        """
        return self._properties.copy()

    def _get_properties(self, *, omit: Sequence[str] = ()) -> dict[str, Any]:
        """
        Return the properties of the themeable, optionally omitting some keys
        """
        d = self.properties
        for k in omit:
            d.pop(k, None)
        return d

    def apply(self, theme: theme) -> None:
        """
        Called by the theme to apply the themeable

        Subclasses should not have to override this method
        """
        blanks = (self.blank_figure, self.blank_ax)
        applys = (self.apply_figure, self.apply_ax)
        do_figure, do_ax = blanks if self.is_blank() else applys

        do_figure(theme.figure, theme.targets)
        for ax in theme.axs:
            do_ax(ax)

    def apply_ax(self, ax: Axes) -> None:
        """
        Called after a chart has been plotted.

        Subclasses can override this method to customize the plot
        according to the theme.

        This method should be implemented as `super().apply_ax()`{.py}
        followed by extracting the portion of the axes specific to this
        themeable then applying the properties.


        Parameters
        ----------
        ax : matplotlib.axes.Axes
        """

    def apply_figure(self, figure: Figure, targets: ThemeTargets) -> None:
        """
        Apply theme to the figure
        """

    def blank_ax(self, ax: Axes) -> None:
        """
        Blank out theme elements
        """

    def blank_figure(self, figure: Figure, targets: ThemeTargets) -> None:
        """
        Blank out elements on the figure
        """


class Themeables(dict[str, themeable]):
    """
    Collection of themeables

    The key is the name of the class.
    """

    def update(self, other: Themeables, **kwargs: Any) -> None:  # pyright: ignore[reportIncompatibleMethodOverride]
        """
        Update themeables with those from `other`

        This method takes care of inserting the `themeable`
        into the underlying dictionary. Before doing the
        insertion, any existing themeables that will be
        affected by a new from `other` will either be merged
        or removed. This makes sure that a general themeable
        of type [](`~plotnine.theme.themeables.text`) can be
        added to override an existing specific one of type
        [](`~plotnine.theme.themeables.axis_text_x`).
        """
        for new in other.values():
            new_key = new.__class__.__name__

            # 1st in the mro is self, the
            # last 2 are (themeable, object)
            for child in new.__class__.mro()[1:-2]:
                child_key = child.__name__
                try:
                    self[child_key].merge(new)
                except KeyError:
                    pass
                except ValueError:
                    # Blank child is will be overridden
                    del self[child_key]

            # Replace a blank ancestor with blank sibling branches so a
            # specific element can override only its branch.
            if not new.is_blank():
                for parent_key in themeable._hierarchy[new_key][1:]:
                    parent = self.get(parent_key)
                    if parent is not None and parent.is_blank():
                        self._blank_children_except(type(parent), new_key)
                        del self[parent_key]

            try:
                self[new_key].merge(new)
            except (KeyError, ValueError):
                # Themeable type is new or
                # could not merge blank element.
                self[new_key] = new

    def _blank_children_except(self, general: type[themeable], keep_key: str):
        """
        Blank sibling branches along the path to `keep_key`

        Starting at `general`, store a blank themeable for each branch
        that does not contain `keep_key`. Descend through the branch
        that contains `keep_key` and repeat until reaching `keep_key`.
        Leave `keep_key` unchanged so the caller can retain its specific
        theme element.
        """
        for child in general.__bases__:
            child_key = child.__name__
            if child_key == keep_key:
                continue
            elif child_key in themeable._hierarchy[keep_key]:
                self._blank_children_except(child, keep_key)
            else:
                self[child_key] = themeable.from_class_name(
                    child_key, element_blank()
                )

    @property
    def _dict(self) -> dict[str, themeable]:
        """
        Themeables in reverse based on the inheritance hierarchy.

        Themeables should be applied or merged in order from general
        to specific. i.e.
            - apply [](`~plotnine.theme.themeables.axis_line`)
              before [](`~plotnine.theme.themeables.axis_line_x`)
            - merge [](`~plotnine.theme.themeables.axis_line_x`)
              into [](`~plotnine.theme.themeables.axis_line`)
        """
        hierarchy = themeable._hierarchy
        result: dict[str, themeable] = {}
        for lst in hierarchy.values():
            for name in reversed(lst):
                if name in self and name not in result:
                    result[name] = self[name]
        return result

    def setup(self, theme: theme) -> None:
        """
        Setup themeables for theming
        """
        # Setup theme elements
        for name, th in self.items():
            if isinstance(th.theme_element, element_base):
                th.theme_element.setup(theme, name)

    def items(self) -> dict_items[str, themeable]:
        """
        List of (name, themeable) in reverse based on the inheritance.
        """
        return self._dict.items()

    def values(self) -> dict_values[str, themeable]:
        """
        List of themeables in reverse based on the inheritance hierarchy.
        """
        return self._dict.values()

    def getp(self, key: str | tuple[str, str], default: Any = None) -> Any:
        """
        Get the value a specific themeable(s) property

        Themeables store theming attribute values in the
        [](`~plotnine.themes.themeables.Themeable.properties`)
        [](`dict`). The goal of this method is to look a value from
        that dictionary, and fallback along the inheritance hierarchy
        of themeables.

        Parameters
        ----------
        key :
            Themeable and property name to lookup. If a `str`,
            the name is assumed to be "value".

        default :
            Value to return if lookup fails
        Returns
        -------
        out : object
            Value

        Raises
        ------
        KeyError
            If key is in not in any of themeables
        """
        if isinstance(key, str):
            key = (key, "value")

        name, prop = key
        hlist = themeable._hierarchy[name]
        scalar = key == "value"
        for th in hlist:
            with suppress(KeyError):
                value = self[th]._properties[prop]
                if not scalar or value is not None:
                    return value

        return default

    def get_ha(self, name: str) -> float:
        """
        Get the horizontal alignment of themeable as a float

        The themeable should be and element_text
        """
        lookup = {"left": 0.0, "center": 0.5, "right": 1.0}
        ha: str | float = self.getp((name, "ha"), "center")
        if isinstance(ha, str):
            ha = lookup[ha]
        return ha

    def get_va(self, name: str) -> float:
        """
        Get the vertical alignment of themeable as a float

        The themeable should be and element_text
        """
        lookup = {
            "bottom": 0.0,
            "center": 0.5,
            "baseline": 0.5,
            "center_baseline": 0.5,
            "top": 1.0,
        }
        va: str | float = self.getp((name, "va"), "center")
        if isinstance(va, str):
            va = lookup[va]
        return va

    def property(self, name: str, key: str = "value") -> Any:
        """
        Get the value a specific themeable(s) property

        Themeables store theming attribute values in the
        [](`~plotnine.theme.themeables.Themeable.properties`)
        [](`dict`). The goal of this method is to look a value from
        that dictionary, and fallback along the inheritance hierarchy
        of themeables.

        Parameters
        ----------
        name : str
            Themeable name
        key : str
            Property name to lookup

        Returns
        -------
        out : object
            Value

        Raises
        ------
        KeyError
            If key is in not in any of themeables
        """
        default = object()
        res = self.getp((name, key), default)
        if res is default:
            hlist = themeable._hierarchy[name]
            msg = f"'{key}' is not in the properties of {hlist}"
            raise KeyError(msg)
        return res

    def is_blank(self, name: str) -> bool:
        """
        Return True if the themeable *name* is blank

        If the *name* is not in the list of themeables then
        the lookup falls back to inheritance hierarchy.
        If none of the themeables are in the hierarchy are
        present, `False` is returned.

        Parameters
        ----------
        name : str
            Themeable, in order of most specific to most
            general.
        """
        for th in themeable._hierarchy[name]:
            if element := self.get(th):
                return element.is_blank()

        return False


class MixinSequenceOfValues(themeable):
    """
    Make themeable also accept a sequence to values

    This makes it possible to apply a different style value similar artists.

    e.g.

        theme(axis_text_x=element_text(color=("red", "green", "blue")))

    The number of values in the list must match the number of objects
    targeted by the themeable..
    """

    def set(
        self, artists: Sequence[Artist], props: dict[str, Any] | None = None
    ) -> None:
        if props is None:
            props = self.properties

        n = len(artists)
        sequence_props = {}
        for name, value in props.items():
            if (
                isinstance(value, (list, tuple, np.ndarray))
                and len(value) == n
            ):
                sequence_props[name] = value

        for key in sequence_props:
            del props[key]

        for a in artists:
            a.set(**props)

        for name, values in sequence_props.items():
            for a, value in zip(artists, values):
                a.set(**{name: value})


def blend_alpha(
    properties: dict[str, Any], key: str = "color"
) -> dict[str, Any]:
    """
    Blend color with alpha

    When setting color property values of matplotlib objects,
    for a color with an alpha channel, we don't want the alpha
    property if any to have any effect on that color.
    """
    if (color := properties.get(key)) is not None:
        if "alpha" in properties:
            properties[key] = to_rgba(color, properties["alpha"])
            properties["alpha"] = None
        elif has_alpha_channel(color):
            properties["alpha"] = None
    return properties


def _set_axis_text_margin(themeable, ax, side: Side | PolarSide):
    """
    Set the gap between axis tick and axis text
    """
    margin = themeable.properties.get("margin")
    if margin is None:
        return
    if (axis := axis_at(ax, side)) is None:
        return
    if side in ("theta_outside", "theta_inside"):
        pad = margin.pt.max
    else:
        pad = getattr(margin.pt, MARGIN_SIDE[side])
    axis.set_tick_params(which="major", pad=pad)


# element_text themeables


class axis_title_x_bottom(themeable):
    """
    x axis label on the bottom

    Parameters
    ----------
    theme_element : element_text
    """

    def apply_figure(self, figure: Figure, targets: ThemeTargets) -> None:
        super().apply_figure(figure, targets)
        if text := targets.axis_title_x_bottom:
            # ha can be a float and is handled by the layout manager
            text.set(**self._get_properties(omit=("margin", "ha")))

    def blank_figure(self, figure: Figure, targets: ThemeTargets) -> None:
        super().blank_figure(figure, targets)
        if text := targets.axis_title_x_bottom:
            text.set_visible(False)


class axis_title_x_top(themeable):
    """
    x axis label on the top

    Parameters
    ----------
    theme_element : element_text
    """

    def apply_figure(self, figure: Figure, targets: ThemeTargets) -> None:
        super().apply_figure(figure, targets)
        if text := targets.axis_title_x_top:
            text.set(**self._get_properties(omit=("margin", "ha")))

    def blank_figure(self, figure: Figure, targets: ThemeTargets) -> None:
        super().blank_figure(figure, targets)
        if text := targets.axis_title_x_top:
            text.set_visible(False)


class axis_title_x(axis_title_x_top, axis_title_x_bottom):
    """
    x axis label

    Parameters
    ----------
    theme_element : element_text
    """


class axis_title_y_left(themeable):
    """
    y axis label on the left

    Parameters
    ----------
    theme_element : element_text
    """

    def apply_figure(self, figure: Figure, targets: ThemeTargets) -> None:
        super().apply_figure(figure, targets)
        if text := targets.axis_title_y_left:
            # va can be a float and is handled by the layout manager
            text.set(**self._get_properties(omit=("margin", "va")))

    def blank_figure(self, figure: Figure, targets: ThemeTargets) -> None:
        super().blank_figure(figure, targets)
        if text := targets.axis_title_y_left:
            text.set_visible(False)


class axis_title_y_right(themeable):
    """
    y axis label on the right

    Parameters
    ----------
    theme_element : element_text
    """

    def apply_figure(self, figure: Figure, targets: ThemeTargets) -> None:
        super().apply_figure(figure, targets)
        if text := targets.axis_title_y_right:
            text.set(**self._get_properties(omit=("margin", "va")))

    def blank_figure(self, figure: Figure, targets: ThemeTargets) -> None:
        super().blank_figure(figure, targets)
        if text := targets.axis_title_y_right:
            text.set_visible(False)


class axis_title_y(axis_title_y_left, axis_title_y_right):
    """
    y axis label

    Parameters
    ----------
    theme_element : element_text
    """


class axis_title(axis_title_x, axis_title_y):
    """
    Axis labels

    Parameters
    ----------
    theme_element : element_text
    """


class legend_title(themeable):
    """
    Legend title

    Parameters
    ----------
    theme_element : element_text
    """

    def apply_figure(self, figure: Figure, targets: ThemeTargets) -> None:
        super().apply_figure(figure, targets)
        if text := targets.legend_title:
            text.set(**self._get_properties(omit=("margin", "ha", "va")))

    def blank_figure(self, figure: Figure, targets: ThemeTargets) -> None:
        super().blank_figure(figure, targets)
        if text := targets.legend_title:
            text.set_visible(False)


class legend_text_legend(MixinSequenceOfValues):
    """
    Legend text for the common legend

    Parameters
    ----------
    theme_element : element_text

    Notes
    -----
    Horizontal alignment `ha` has no effect when the text is to the
    left or to the right. Likewise vertical alignment `va` has no
    effect when the text at the top or the bottom.
    """

    def apply_figure(self, figure: Figure, targets: ThemeTargets) -> None:
        super().apply_figure(figure, targets)
        if texts := targets.legend_text_legend:
            self.set(
                texts,
                self._get_properties(omit=("margin", "ha", "va")),
            )

    def blank_figure(self, figure: Figure, targets: ThemeTargets) -> None:
        super().blank_figure(figure, targets)
        if texts := targets.legend_text_legend:
            for text in texts:
                text.set_visible(False)


class legend_text_colorbar(MixinSequenceOfValues):
    """
    Colorbar text

    Parameters
    ----------
    theme_element : element_text

    Notes
    -----
    Horizontal alignment `ha` has no effect when the text is to the
    left or to the right. Likewise vertical alignment `va` has no
    effect when the text at the top or the bottom.
    """

    def apply_figure(self, figure: Figure, targets: ThemeTargets) -> None:
        super().apply_figure(figure, targets)
        if texts := targets.legend_text_colorbar:
            self.set(
                texts,
                self._get_properties(omit=("margin", "ha", "va")),
            )

    def blank_figure(self, figure: Figure, targets: ThemeTargets) -> None:
        super().blank_figure(figure, targets)
        if texts := targets.legend_text_colorbar:
            for text in texts:
                text.set_visible(False)


legend_text_colourbar = legend_text_colorbar


class legend_text(legend_text_legend, legend_text_colorbar):
    """
    Legend text

    Parameters
    ----------
    theme_element : element_text
    """


class plot_title(themeable):
    """
    Plot title

    Parameters
    ----------
    theme_element : element_text

    Notes
    -----
    The default horizontal alignment for the title is center. However the
    title will be left aligned if and only if there is a subtitle and its
    horizontal alignment has not been set (so it defaults to the left).

    The defaults ensure that, short titles are not awkwardly left-aligned,
    and that a title and a subtitle will not be awkwardly mis-aligned in
    the center or with different alignments.
    """

    def apply_figure(self, figure: Figure, targets: ThemeTargets) -> None:
        super().apply_figure(figure, targets)
        if text := targets.plot_title:
            # ha can be a float and is handled by the layout manager
            text.set(**self._get_properties(omit=("margin", "ha")))

    def blank_figure(self, figure: Figure, targets: ThemeTargets) -> None:
        super().blank_figure(figure, targets)
        if text := targets.plot_title:
            text.set_visible(False)


class plot_subtitle(themeable):
    """
    Plot subtitle

    Parameters
    ----------
    theme_element : element_text

    Notes
    -----
    The default horizontal alignment for the subtitle is left. And when
    it is present, by default it drags the title to the left. The subtitle
    drags the title to the left only if none of the two has their horizontal
    alignment are set.
    """

    def apply_figure(self, figure: Figure, targets: ThemeTargets) -> None:
        super().apply_figure(figure, targets)
        if text := targets.plot_subtitle:
            text.set(**self._get_properties(omit=("margin",)))

    def blank_figure(self, figure: Figure, targets: ThemeTargets) -> None:
        super().blank_figure(figure, targets)
        if text := targets.plot_subtitle:
            text.set_visible(False)


class plot_caption(themeable):
    """
    Plot caption

    Parameters
    ----------
    theme_element : element_text
    """

    def apply_figure(self, figure: Figure, targets: ThemeTargets) -> None:
        super().apply_figure(figure, targets)
        if text := targets.plot_caption:
            text.set(**self._get_properties(omit=("margin",)))

    def blank_figure(self, figure: Figure, targets: ThemeTargets) -> None:
        super().blank_figure(figure, targets)
        if text := targets.plot_caption:
            text.set_visible(False)


class plot_footer(themeable):
    """
    Plot footer

    Parameters
    ----------
    theme_element : element_text
    """

    def apply_figure(self, figure: Figure, targets: ThemeTargets) -> None:
        super().apply_figure(figure, targets)
        if text := targets.plot_footer:
            text.set(**self._get_properties(omit=("margin",)))

    def blank_figure(self, figure: Figure, targets: ThemeTargets) -> None:
        super().blank_figure(figure, targets)
        if text := targets.plot_footer:
            text.set_visible(False)


class plot_tag(themeable):
    """
    Plot tag

    Parameters
    ----------
    theme_element : element_text

    Notes
    -----
    The `ha` & `va` of element_text have no effect in some cases. e.g.
    if [](:class:`~plotnine.themes.themeable.plot_tag_position`) is "margin"
    and the tag is at the top it cannot be vertically aligned.

    Also `ha` & `va` can be floats if it makes sense to justify the tag
    over a span. e.g. along the panel or plot, or when aligning with
    other tags in a composition.
    """

    def apply_figure(self, figure: Figure, targets: ThemeTargets) -> None:
        super().apply_figure(figure, targets)
        props = self._get_properties(omit=("margin",))

        if "va" in props and not isinstance(props["va"], str):
            del props["va"]

        if "ha" in props and not isinstance(props["ha"], str):
            del props["ha"]

        if text := targets.plot_tag:
            text.set(**props)

    def blank_figure(self, figure: Figure, targets: ThemeTargets) -> None:
        super().blank_figure(figure, targets)
        if text := targets.plot_tag:
            text.set_visible(False)


class plot_title_position(themeable):
    """
    How to align the plot title and plot subtitle

    Parameters
    ----------
    theme_element : Literal["panel", "plot"], default = "panel"
        If "panel", the title / subtitle are aligned with respect
        to the panels. If "plot", they are aligned with the plot,
        excluding the margin space
    """


class plot_caption_position(themeable):
    """
    How to align the plot caption

    Parameters
    ----------
    theme_element : Literal["panel", "plot"], default = "panel"
        If "panel", the caption is aligned with respect to the
        panels. If "plot", it is aligned with the plot, excluding
        the margin space.
    """


class plot_footer_position(themeable):
    """
    How to align the plot footer

    Parameters
    ----------
    theme_element : Literal["panel", "plot"], default = "plot"
        If "panel", the footer is aligned with respect to the
        panels. If "plot", it is aligned with the plot, excluding
        the margin space.
    """


class plot_tag_location(themeable):
    """
    The area where the tag will be positioned

    Parameters
    ----------
    theme_element : Literal["margin", "plot", "panel"], default = "margin"
        If "margin", it is placed within the plot_margin.
        If "plot", it is placed in the figure, ignoring any margins.
        If "panel", it is placed within the panel area.
    """


class plot_tag_position(themeable):
    """
    Position of the tag

    Parameters
    ----------
    theme_element : Literal["topleft", "top", "topright", "left" \
                    "right", "bottomleft", "bottom", "bottomleft"] \
                    | tuple[float, float], default = "topleft"
        If the value is a string, the tag will be managed by the layout
        manager. If it is a tuple of (x, y) coordinates, they should be
        in figure space and the tag will be ignored by the layout manager.
    """


class strip_text_x_top(MixinSequenceOfValues):
    """
    Facet labels on the top

    Parameters
    ----------
    theme_element : element_text
    """

    def apply_figure(self, figure: Figure, targets: ThemeTargets) -> None:
        super().apply_figure(figure, targets)
        if texts := targets.strip_text_x_top:
            self.set(texts, self._get_properties(omit=("margin", "ha", "va")))

    def blank_figure(self, figure: Figure, targets: ThemeTargets) -> None:
        super().blank_figure(figure, targets)
        if texts := targets.strip_text_x_top:
            for text in texts:
                text.set_visible(False)


class strip_text_x_bottom(MixinSequenceOfValues):
    """
    Facet labels on the bottom

    Parameters
    ----------
    theme_element : element_text
    """

    def apply_figure(self, figure: Figure, targets: ThemeTargets) -> None:
        super().apply_figure(figure, targets)
        if texts := targets.strip_text_x_bottom:
            self.set(texts, self._get_properties(omit=("margin", "ha", "va")))

    def blank_figure(self, figure: Figure, targets: ThemeTargets) -> None:
        super().blank_figure(figure, targets)
        if texts := targets.strip_text_x_bottom:
            for text in texts:
                text.set_visible(False)


class strip_text_x(strip_text_x_top, strip_text_x_bottom):
    """
    Facet labels along the horizontal axis

    Parameters
    ----------
    theme_element : element_text
    """


class strip_text_y_left(MixinSequenceOfValues):
    """
    Facet labels on the left

    Parameters
    ----------
    theme_element : element_text
    """

    def apply_figure(self, figure: Figure, targets: ThemeTargets) -> None:
        super().apply_figure(figure, targets)
        if texts := targets.strip_text_y_left:
            self.set(texts, self._get_properties(omit=("margin", "ha", "va")))

    def blank_figure(self, figure: Figure, targets: ThemeTargets) -> None:
        super().blank_figure(figure, targets)
        if texts := targets.strip_text_y_left:
            for text in texts:
                text.set_visible(False)


class strip_text_y_right(MixinSequenceOfValues):
    """
    Facet labels on the right

    Parameters
    ----------
    theme_element : element_text
    """

    def apply_figure(self, figure: Figure, targets: ThemeTargets) -> None:
        super().apply_figure(figure, targets)
        if texts := targets.strip_text_y_right:
            self.set(texts, self._get_properties(omit=("margin", "ha", "va")))

    def blank_figure(self, figure: Figure, targets: ThemeTargets) -> None:
        super().blank_figure(figure, targets)
        if texts := targets.strip_text_y_right:
            for text in texts:
                text.set_visible(False)


class strip_text_y(strip_text_y_left, strip_text_y_right):
    """
    Facet labels along the vertical axis

    Parameters
    ----------
    theme_element : element_text
    """


class strip_text(strip_text_x, strip_text_y):
    """
    Facet labels along both axes

    Parameters
    ----------
    theme_element : element_text
    """


class title(
    axis_title,
    legend_title,
    plot_title,
    plot_subtitle,
    plot_caption,
    plot_footer,
    plot_tag,
):
    """
    All titles on the plot

    Parameters
    ----------
    theme_element : element_text
    """


class axis_text_x_bottom(MixinSequenceOfValues):
    """
    x-axis tick labels on the bottom

    Parameters
    ----------
    theme_element : element_text
    """

    def apply_ax(self, ax: Axes) -> None:
        super().apply_ax(ax)
        if (axis := axis_at(ax, "bottom")) is None:
            return
        labels = [t.label1 for t in axis.get_major_ticks()]
        properties = self._get_properties(omit=("margin", "va"))
        if (
            self._properties.get("rotation_mode") == "anchor"
            and self._properties.get("va") is not None
        ):
            properties["va"] = self._properties["va"]
        self.set(labels, properties)
        _set_axis_text_margin(self, ax, "bottom")

    def blank_ax(self, ax: Axes) -> None:
        super().blank_ax(ax)
        if (axis := axis_at(ax, "bottom")) is None:
            return
        for t in axis.get_major_ticks():
            t.label1.set_visible(False)


class axis_text_x_top(MixinSequenceOfValues):
    """
    x-axis tick labels on the top

    Parameters
    ----------
    theme_element : element_text
    """

    def apply_ax(self, ax: Axes) -> None:
        super().apply_ax(ax)
        if (axis := axis_at(ax, "top")) is None:
            return
        labels = [t.label2 for t in axis.get_major_ticks()]
        properties = self._get_properties(omit=("margin", "va"))
        if (
            self._properties.get("rotation_mode") == "anchor"
            and self._properties.get("va") is not None
        ):
            properties["va"] = self._properties["va"]
        self.set(labels, properties)
        _set_axis_text_margin(self, ax, "top")

    def blank_ax(self, ax: Axes) -> None:
        super().blank_ax(ax)
        if (axis := axis_at(ax, "top")) is None:
            return
        for t in axis.get_major_ticks():
            t.label2.set_visible(False)


class axis_text_theta_outside(MixinSequenceOfValues):
    """
    theta-axis tick labels at the outer (rim) boundary

    Parameters
    ----------
    theme_element : element_text
    """

    def apply_ax(self, ax: Axes) -> None:
        super().apply_ax(ax)
        if (axis := axis_at(ax, "theta_outside")) is None:
            return
        labels = [t.label2 for t in axis.get_major_ticks()]
        self.set(labels, self._get_properties(omit=("margin", "ha", "va")))
        _set_axis_text_margin(self, ax, "theta_outside")

    def blank_ax(self, ax: Axes) -> None:
        super().blank_ax(ax)
        if (axis := axis_at(ax, "theta_outside")) is None:
            return
        for t in axis.get_major_ticks():
            t.label2.set_visible(False)


class axis_text_theta_inside(MixinSequenceOfValues):
    """
    theta-axis tick labels at the inner (donut-hole) boundary

    Parameters
    ----------
    theme_element : element_text
    """

    def apply_ax(self, ax: Axes) -> None:
        super().apply_ax(ax)
        if (axis := axis_at(ax, "theta_inside")) is None:
            return
        labels = [t.label1 for t in axis.get_major_ticks()]
        self.set(labels, self._get_properties(omit=("margin", "ha", "va")))
        _set_axis_text_margin(self, ax, "theta_inside")

    def blank_ax(self, ax: Axes) -> None:
        super().blank_ax(ax)
        if (axis := axis_at(ax, "theta_inside")) is None:
            return
        for t in axis.get_major_ticks():
            t.label1.set_visible(False)


class axis_text_theta(axis_text_theta_outside, axis_text_theta_inside):
    """
    theta-axis tick labels

    Parameters
    ----------
    theme_element : element_text
    """


class axis_text_x(axis_text_x_top, axis_text_x_bottom, axis_text_theta):
    """
    x-axis tick labels

    Parameters
    ----------
    theme_element : element_text
    """


class axis_text_y_left(MixinSequenceOfValues):
    """
    y-axis tick labels on the left

    Parameters
    ----------
    theme_element : element_text
    """

    def apply_ax(self, ax: Axes) -> None:
        super().apply_ax(ax)
        if (axis := axis_at(ax, "left")) is None:
            return
        labels = [t.label1 for t in axis.get_major_ticks()]
        self.set(labels, self._get_properties(omit=("margin", "ha")))
        _set_axis_text_margin(self, ax, "left")

    def blank_ax(self, ax: Axes) -> None:
        super().blank_ax(ax)
        if (axis := axis_at(ax, "left")) is None:
            return
        for t in axis.get_major_ticks():
            t.label1.set_visible(False)


class axis_text_y_right(MixinSequenceOfValues):
    """
    y-axis tick labels on the right

    Parameters
    ----------
    theme_element : element_text
    """

    def apply_ax(self, ax: Axes) -> None:
        super().apply_ax(ax)
        if (axis := axis_at(ax, "right")) is None:
            return
        labels = [t.label2 for t in axis.get_major_ticks()]
        self.set(labels, self._get_properties(omit=("margin", "ha")))
        _set_axis_text_margin(self, ax, "right")

    def blank_ax(self, ax: Axes) -> None:
        super().blank_ax(ax)
        if (axis := axis_at(ax, "right")) is None:
            return
        for t in axis.get_major_ticks():
            t.label2.set_visible(False)


class axis_text_r_start(MixinSequenceOfValues):
    """
    r-axis tick labels at the start-angle spoke

    Parameters
    ----------
    theme_element : element_text
    """

    def apply_ax(self, ax: Axes) -> None:
        super().apply_ax(ax)
        if (axis := axis_at(ax, "r_start")) is None:
            return
        labels = [t.label1 for t in axis.get_major_ticks()]
        self.set(labels, self._get_properties(omit=("margin", "ha")))
        _set_axis_text_margin(self, ax, "r_start")

    def blank_ax(self, ax: Axes) -> None:
        super().blank_ax(ax)
        if (axis := axis_at(ax, "r_start")) is None:
            return
        for t in axis.get_major_ticks():
            t.label1.set_visible(False)


class axis_text_r_end(MixinSequenceOfValues):
    """
    r-axis tick labels at the end-angle spoke

    Parameters
    ----------
    theme_element : element_text
    """

    def apply_ax(self, ax: Axes) -> None:
        super().apply_ax(ax)
        if (axis := axis_at(ax, "r_end")) is None:
            return
        labels = [t.label2 for t in axis.get_major_ticks()]
        self.set(labels, self._get_properties(omit=("margin", "ha")))
        _set_axis_text_margin(self, ax, "r_end")

    def blank_ax(self, ax: Axes) -> None:
        super().blank_ax(ax)
        if (axis := axis_at(ax, "r_end")) is None:
            return
        for t in axis.get_major_ticks():
            t.label2.set_visible(False)


class axis_text_r(axis_text_r_start, axis_text_r_end):
    """
    r-axis tick labels

    Parameters
    ----------
    theme_element : element_text
    """


class axis_text_y(axis_text_y_left, axis_text_y_right, axis_text_r):
    """
    y-axis tick labels

    Parameters
    ----------
    theme_element : element_text
    """


class axis_text(axis_text_x, axis_text_y):
    """
    Axis tick labels

    Parameters
    ----------
    theme_element : element_text
    """


class text(axis_text, legend_text, strip_text, title):
    """
    All text elements in the plot

    Parameters
    ----------
    theme_element : element_text
    """

    @property
    def rcParams(self) -> dict[RcKeyType, Any]:
        rcParams = super().rcParams

        family = self.properties.get("family")

        style = self.properties.get("style")
        weight = self.properties.get("weight")
        size = self.properties.get("size")
        color = self.properties.get("color")

        if family:
            rcParams["font.family"] = family
        if style:
            rcParams["font.style"] = style
        if weight:
            rcParams["font.weight"] = weight
        if size:
            rcParams["font.size"] = size
            rcParams["xtick.labelsize"] = size
            rcParams["ytick.labelsize"] = size
            rcParams["legend.fontsize"] = size
        if color:
            rcParams["text.color"] = color

        return rcParams


# element_line themeables


def _style_axis_line(themeable, ax, side):
    """
    Style the spine on one side, when that side carries an axis

    A side that carries no axis is never styled. Styling also shows
    the spine: a blank ancestor themeable (applied general-to-specific
    before this one) may have hidden it, and the explicitly set
    themeable wins. The spine name equals the side
    (`bottom`/`top`/`left`/`right`).
    """
    if side not in getattr(ax, "sides_with_an_axis", ()):
        return
    properties = themeable._get_properties(omit=("solid_capstyle",))
    # MPL has a default zorder of 2.5 for spines, so layers 3+ would be
    # drawn on top of the spines
    if "zorder" not in properties:
        properties["zorder"] = 10000
    properties.setdefault("visible", True)
    ax.spines[side].set(**properties)


def _style_polar_axis_line(themeable, ax, spine):
    """
    Style a polar spine and show it

    Mirrors `_style_axis_line`: an explicitly themed (non-blank) spine
    is shown (`visible=True`) even if matplotlib's own geometry-driven
    default would hide it (e.g. a full circle has no `start`/`end`
    spokes). Visibility goes through `p9RadialAxes.set_spine_visible`
    rather than the `properties` dict, since that's what makes the
    choice stick across draws.
    """
    properties = themeable._get_properties(omit=("solid_capstyle",))
    visible = properties.pop("visible", True)
    if "zorder" not in properties:
        properties["zorder"] = 10000
    ax.spines[spine].set(**properties)
    ax.set_spine_visible(spine, visible)


def _blank_polar_axis_line(ax, spine):
    """
    Hide a polar spine

    A plain `Axes` has no matching spine name, so this is a safe no-op
    for cartesian axes. It's reachable from every `blank_ax` call, polar
    or not, since `axis_line_theta`/`axis_line_r` nest under
    `axis_line_x`/`axis_line_y`. `p9RadialAxes.set_spine_visible` is what
    makes this choice stick across draws.
    """
    if spine in ax.spines:
        ax.set_spine_visible(spine, False)


class axis_line_x_bottom(themeable):
    """
    x-axis line on the bottom
    """

    def apply_ax(self, ax: Axes) -> None:
        super().apply_ax(ax)
        _style_axis_line(self, ax, "bottom")

    def blank_ax(self, ax: Axes) -> None:
        super().blank_ax(ax)
        if "bottom" in ax.spines:
            ax.spines["bottom"].set_visible(False)


class axis_line_x_top(themeable):
    """
    x-axis line on the top
    """

    def apply_ax(self, ax: Axes) -> None:
        super().apply_ax(ax)
        _style_axis_line(self, ax, "top")

    def blank_ax(self, ax: Axes) -> None:
        super().blank_ax(ax)
        if "top" in ax.spines:
            ax.spines["top"].set_visible(False)


class axis_line_theta_inside(themeable):
    """
    theta-axis line on the inner boundary
    """

    def apply_ax(self, ax: Axes) -> None:
        super().apply_ax(ax)
        if axis_at(ax, "theta_inside") is None:
            return
        _style_polar_axis_line(self, ax, "inner")

    def blank_ax(self, ax: Axes) -> None:
        super().blank_ax(ax)
        _blank_polar_axis_line(ax, "inner")


class axis_line_theta_outside(themeable):
    """
    theta-axis line on the outer boundary
    """

    def apply_ax(self, ax: Axes) -> None:
        super().apply_ax(ax)
        if axis_at(ax, "theta_outside") is None:
            return
        _style_polar_axis_line(self, ax, "polar")

    def blank_ax(self, ax: Axes) -> None:
        super().blank_ax(ax)
        _blank_polar_axis_line(ax, "polar")


class axis_line_theta(axis_line_theta_inside, axis_line_theta_outside):
    """
    theta-axis line

    Parameters
    ----------
    theme_element : element_line
    """


class axis_line_x(axis_line_x_top, axis_line_x_bottom, axis_line_theta):
    """
    x-axis line

    Parameters
    ----------
    theme_element : element_line
    """


class axis_line_y_left(themeable):
    """
    y-axis line on the left
    """

    def apply_ax(self, ax: Axes) -> None:
        super().apply_ax(ax)
        _style_axis_line(self, ax, "left")

    def blank_ax(self, ax: Axes) -> None:
        super().blank_ax(ax)
        if "left" in ax.spines:
            ax.spines["left"].set_visible(False)


class axis_line_y_right(themeable):
    """
    y-axis line on the right
    """

    def apply_ax(self, ax: Axes) -> None:
        super().apply_ax(ax)
        _style_axis_line(self, ax, "right")

    def blank_ax(self, ax: Axes) -> None:
        super().blank_ax(ax)
        if "right" in ax.spines:
            ax.spines["right"].set_visible(False)


class axis_line_r_start(themeable):
    """
    r-axis line at the start angle
    """

    def apply_ax(self, ax: Axes) -> None:
        super().apply_ax(ax)
        if axis_at(ax, "r_start") is None:
            return
        _style_polar_axis_line(self, ax, "start")

    def blank_ax(self, ax: Axes) -> None:
        super().blank_ax(ax)
        _blank_polar_axis_line(ax, "start")


class axis_line_r_end(themeable):
    """
    r-axis line at the end angle
    """

    def apply_ax(self, ax: Axes) -> None:
        super().apply_ax(ax)
        if axis_at(ax, "r_end") is None:
            return
        _style_polar_axis_line(self, ax, "end")

    def blank_ax(self, ax: Axes) -> None:
        super().blank_ax(ax)
        _blank_polar_axis_line(ax, "end")


class axis_line_r(axis_line_r_start, axis_line_r_end):
    """
    r-axis line

    Parameters
    ----------
    theme_element : element_line
    """


class axis_line_y(axis_line_y_left, axis_line_y_right, axis_line_r):
    """
    y-axis line

    Parameters
    ----------
    theme_element : element_line
    """


class axis_line(axis_line_x, axis_line_y):
    """
    x & y axis lines

    Parameters
    ----------
    theme_element : element_line
    """


def _style_axis_ticks(themeable, ax, which, side: Side | PolarSide):
    """
    Style the tick lines on one side of an axis

    The side implies the axis — primary or secondary, whichever
    occupies it. A side with no active ticks is not styled; theming
    should not make hidden ticks visible again.
    """
    if (axis := axis_at(ax, side)) is None:
        return

    # We have to use both Axis.set_tick_params() and Tick.tickline.set().
    # Splitting the properties lets set_tick_params keep a record of the
    # ones it cares about so it does not undo them. GH703
    # https://github.com/matplotlib/matplotlib/issues/26008
    tick_params = {}
    properties = themeable.properties
    with suppress(KeyError):
        tick_params["width"] = properties.pop("linewidth")
    with suppress(KeyError):
        tick_params["color"] = properties.pop("color")

    if tick_params:
        axis.set_tick_params(which=which, **tick_params)

    attr = side_artists(side)[0]
    ticks = (
        axis.get_minor_ticks() if which == "minor" else axis.get_major_ticks()
    )
    themeable.set([getattr(t, attr) for t in ticks], properties)


def _blank_axis_ticks(ax, which, side: Side | PolarSide):
    """
    Hide the tick lines on one side of an axis
    """
    if (axis := axis_at(ax, side)) is None:
        return
    attr = side_artists(side)[0]
    ticks = (
        axis.get_minor_ticks() if which == "minor" else axis.get_major_ticks()
    )
    for tick in ticks:
        getattr(tick, attr).set_visible(False)


class axis_ticks_minor_x_bottom(MixinSequenceOfValues):
    """
    x-axis minor tick lines on the bottom
    """

    def apply_ax(self, ax: Axes) -> None:
        super().apply_ax(ax)
        _style_axis_ticks(self, ax, "minor", "bottom")

    def blank_ax(self, ax: Axes) -> None:
        super().blank_ax(ax)
        _blank_axis_ticks(ax, "minor", "bottom")


class axis_ticks_minor_x_top(MixinSequenceOfValues):
    """
    x-axis minor tick lines on the top
    """

    def apply_ax(self, ax: Axes) -> None:
        super().apply_ax(ax)
        _style_axis_ticks(self, ax, "minor", "top")

    def blank_ax(self, ax: Axes) -> None:
        super().blank_ax(ax)
        _blank_axis_ticks(ax, "minor", "top")


class axis_ticks_minor_theta_outside(MixinSequenceOfValues):
    """
    theta-axis minor tick lines at the outer (rim) boundary
    """

    def apply_ax(self, ax: Axes) -> None:
        super().apply_ax(ax)
        _style_axis_ticks(self, ax, "minor", "theta_outside")

    def blank_ax(self, ax: Axes) -> None:
        super().blank_ax(ax)
        _blank_axis_ticks(ax, "minor", "theta_outside")


class axis_ticks_minor_theta_inside(MixinSequenceOfValues):
    """
    theta-axis minor tick lines at the inner (donut-hole) boundary
    """

    def apply_ax(self, ax: Axes) -> None:
        super().apply_ax(ax)
        _style_axis_ticks(self, ax, "minor", "theta_inside")

    def blank_ax(self, ax: Axes) -> None:
        super().blank_ax(ax)
        _blank_axis_ticks(ax, "minor", "theta_inside")


class axis_ticks_minor_theta(
    axis_ticks_minor_theta_outside, axis_ticks_minor_theta_inside
):
    """
    theta-axis minor tick lines

    Parameters
    ----------
    theme_element : element_line
    """


class axis_ticks_minor_x(
    axis_ticks_minor_x_top, axis_ticks_minor_x_bottom, axis_ticks_minor_theta
):
    """
    x-axis minor tick lines

    Parameters
    ----------
    theme_element : element_line
    """


class axis_ticks_minor_y_left(MixinSequenceOfValues):
    """
    y-axis minor tick lines on the left
    """

    def apply_ax(self, ax: Axes) -> None:
        super().apply_ax(ax)
        _style_axis_ticks(self, ax, "minor", "left")

    def blank_ax(self, ax: Axes) -> None:
        super().blank_ax(ax)
        _blank_axis_ticks(ax, "minor", "left")


class axis_ticks_minor_y_right(MixinSequenceOfValues):
    """
    y-axis minor tick lines on the right
    """

    def apply_ax(self, ax: Axes) -> None:
        super().apply_ax(ax)
        _style_axis_ticks(self, ax, "minor", "right")

    def blank_ax(self, ax: Axes) -> None:
        super().blank_ax(ax)
        _blank_axis_ticks(ax, "minor", "right")


class axis_ticks_minor_r_start(MixinSequenceOfValues):
    """
    r-axis minor tick lines at the start-angle spoke
    """

    def apply_ax(self, ax: Axes) -> None:
        super().apply_ax(ax)
        _style_axis_ticks(self, ax, "minor", "r_start")

    def blank_ax(self, ax: Axes) -> None:
        super().blank_ax(ax)
        _blank_axis_ticks(ax, "minor", "r_start")


class axis_ticks_minor_r_end(MixinSequenceOfValues):
    """
    r-axis minor tick lines at the end-angle spoke
    """

    def apply_ax(self, ax: Axes) -> None:
        super().apply_ax(ax)
        _style_axis_ticks(self, ax, "minor", "r_end")

    def blank_ax(self, ax: Axes) -> None:
        super().blank_ax(ax)
        _blank_axis_ticks(ax, "minor", "r_end")


class axis_ticks_minor_r(axis_ticks_minor_r_start, axis_ticks_minor_r_end):
    """
    r-axis minor tick lines

    Parameters
    ----------
    theme_element : element_line
    """


class axis_ticks_minor_y(
    axis_ticks_minor_y_left, axis_ticks_minor_y_right, axis_ticks_minor_r
):
    """
    y-axis minor tick lines

    Parameters
    ----------
    theme_element : element_line
    """


class axis_ticks_major_x_bottom(MixinSequenceOfValues):
    """
    x-axis major tick lines on the bottom
    """

    def apply_ax(self, ax: Axes) -> None:
        super().apply_ax(ax)
        _style_axis_ticks(self, ax, "major", "bottom")

    def blank_ax(self, ax: Axes) -> None:
        super().blank_ax(ax)
        _blank_axis_ticks(ax, "major", "bottom")


class axis_ticks_major_x_top(MixinSequenceOfValues):
    """
    x-axis major tick lines on the top
    """

    def apply_ax(self, ax: Axes) -> None:
        super().apply_ax(ax)
        _style_axis_ticks(self, ax, "major", "top")

    def blank_ax(self, ax: Axes) -> None:
        super().blank_ax(ax)
        _blank_axis_ticks(ax, "major", "top")


class axis_ticks_major_theta_outside(MixinSequenceOfValues):
    """
    theta-axis major tick lines at the outer (rim) boundary
    """

    def apply_ax(self, ax: Axes) -> None:
        super().apply_ax(ax)
        _style_axis_ticks(self, ax, "major", "theta_outside")

    def blank_ax(self, ax: Axes) -> None:
        super().blank_ax(ax)
        _blank_axis_ticks(ax, "major", "theta_outside")


class axis_ticks_major_theta_inside(MixinSequenceOfValues):
    """
    theta-axis major tick lines at the inner (donut-hole) boundary
    """

    def apply_ax(self, ax: Axes) -> None:
        super().apply_ax(ax)
        _style_axis_ticks(self, ax, "major", "theta_inside")

    def blank_ax(self, ax: Axes) -> None:
        super().blank_ax(ax)
        _blank_axis_ticks(ax, "major", "theta_inside")


class axis_ticks_major_theta(
    axis_ticks_major_theta_outside, axis_ticks_major_theta_inside
):
    """
    theta-axis major tick lines

    Parameters
    ----------
    theme_element : element_line
    """


class axis_ticks_major_x(
    axis_ticks_major_x_top, axis_ticks_major_x_bottom, axis_ticks_major_theta
):
    """
    x-axis major tick lines

    Parameters
    ----------
    theme_element : element_line
    """


class axis_ticks_major_y_left(MixinSequenceOfValues):
    """
    y-axis major tick lines on the left
    """

    def apply_ax(self, ax: Axes) -> None:
        super().apply_ax(ax)
        _style_axis_ticks(self, ax, "major", "left")

    def blank_ax(self, ax: Axes) -> None:
        super().blank_ax(ax)
        _blank_axis_ticks(ax, "major", "left")


class axis_ticks_major_y_right(MixinSequenceOfValues):
    """
    y-axis major tick lines on the right
    """

    def apply_ax(self, ax: Axes) -> None:
        super().apply_ax(ax)
        _style_axis_ticks(self, ax, "major", "right")

    def blank_ax(self, ax: Axes) -> None:
        super().blank_ax(ax)
        _blank_axis_ticks(ax, "major", "right")


class axis_ticks_major_r_start(MixinSequenceOfValues):
    """
    r-axis major tick lines at the start-angle spoke
    """

    def apply_ax(self, ax: Axes) -> None:
        super().apply_ax(ax)
        _style_axis_ticks(self, ax, "major", "r_start")

    def blank_ax(self, ax: Axes) -> None:
        super().blank_ax(ax)
        _blank_axis_ticks(ax, "major", "r_start")


class axis_ticks_major_r_end(MixinSequenceOfValues):
    """
    r-axis major tick lines at the end-angle spoke
    """

    def apply_ax(self, ax: Axes) -> None:
        super().apply_ax(ax)
        _style_axis_ticks(self, ax, "major", "r_end")

    def blank_ax(self, ax: Axes) -> None:
        super().blank_ax(ax)
        _blank_axis_ticks(ax, "major", "r_end")


class axis_ticks_major_r(axis_ticks_major_r_start, axis_ticks_major_r_end):
    """
    r-axis major tick lines

    Parameters
    ----------
    theme_element : element_line
    """


class axis_ticks_major_y(
    axis_ticks_major_y_left, axis_ticks_major_y_right, axis_ticks_major_r
):
    """
    y-axis major tick lines

    Parameters
    ----------
    theme_element : element_line
    """


class axis_ticks_major(axis_ticks_major_x, axis_ticks_major_y):
    """
    x & y axis major tick lines

    Parameters
    ----------
    theme_element : element_line
    """


class axis_ticks_minor(axis_ticks_minor_x, axis_ticks_minor_y):
    """
    x & y axis minor tick lines

    Parameters
    ----------
    theme_element : element_line
    """


class axis_ticks_x(axis_ticks_major_x, axis_ticks_minor_x):
    """
    x major and minor axis tick lines

    Parameters
    ----------
    theme_element : element_line
    """


class axis_ticks_y(axis_ticks_major_y, axis_ticks_minor_y):
    """
    y major and minor axis tick lines

    Parameters
    ----------
    theme_element : element_line
    """


class axis_ticks(axis_ticks_major, axis_ticks_minor):
    """
    x & y major and minor axis tick lines

    Parameters
    ----------
    theme_element : element_line
    """


class legend_ticks(themeable):
    """
    The ticks on a legend

    Parameters
    ----------
    theme_element : element_line
    """

    def apply_figure(self, figure: Figure, targets: ThemeTargets) -> None:
        super().apply_figure(figure, targets)
        if coll := targets.legend_ticks:
            coll.set(**self._get_properties(omit=("solid_capstyle",)))

    def blank_figure(self, figure: Figure, targets: ThemeTargets) -> None:
        super().blank_figure(figure, targets)
        if coll := targets.legend_ticks:
            coll.set_visible(False)


class legend_axis_line(legend_ticks):
    """Line along the boundary of binned legend keys"""

    def apply_figure(self, figure: Figure, targets: ThemeTargets) -> None:
        super().apply_figure(figure, targets)
        if line := targets.legend_axis_line:
            line.set(**self._get_properties(omit=("solid_capstyle",)))

    def blank_figure(self, figure: Figure, targets: ThemeTargets) -> None:
        super().blank_figure(figure, targets)
        if line := targets.legend_axis_line:
            line.set_visible(False)


class panel_grid_major_x(themeable):
    """
    Vertical major grid lines

    Parameters
    ----------
    theme_element : element_line
    """

    def apply_ax(self, ax: Axes) -> None:
        super().apply_ax(ax)
        ax.xaxis.grid(which="major", **blend_alpha(self.properties))

    def blank_ax(self, ax: Axes) -> None:
        super().blank_ax(ax)
        ax.grid(False, which="major", axis="x")


class panel_grid_major_y(themeable):
    """
    Horizontal major grid lines

    Parameters
    ----------
    theme_element : element_line
    """

    def apply_ax(self, ax: Axes) -> None:
        super().apply_ax(ax)
        ax.yaxis.grid(which="major", **blend_alpha(self.properties))

    def blank_ax(self, ax: Axes) -> None:
        super().blank_ax(ax)
        ax.grid(False, which="major", axis="y")


class panel_grid_minor_x(themeable):
    """
    Vertical minor grid lines

    Parameters
    ----------
    theme_element : element_line
    """

    def apply_ax(self, ax: Axes) -> None:
        super().apply_ax(ax)
        ax.xaxis.grid(which="minor", **self.properties)

    def blank_ax(self, ax: Axes) -> None:
        super().blank_ax(ax)
        ax.grid(False, which="minor", axis="x")


class panel_grid_minor_y(themeable):
    """
    Horizontal minor grid lines

    Parameters
    ----------
    theme_element : element_line
    """

    def apply_ax(self, ax: Axes) -> None:
        super().apply_ax(ax)
        ax.yaxis.grid(which="minor", **self.properties)

    def blank_ax(self, ax: Axes) -> None:
        super().blank_ax(ax)
        ax.grid(False, which="minor", axis="y")


class panel_grid_major(panel_grid_major_x, panel_grid_major_y):
    """
    Major grid lines

    Parameters
    ----------
    theme_element : element_line
    """


class panel_grid_minor(panel_grid_minor_x, panel_grid_minor_y):
    """
    Minor grid lines

    Parameters
    ----------
    theme_element : element_line
    """


class panel_grid(panel_grid_major, panel_grid_minor):
    """
    Grid lines

    Parameters
    ----------
    theme_element : element_line
    """


class plot_footer_line(themeable):
    """
    Line above the footer

    Parameters
    ----------
    theme_element : element_line
    """

    def apply_figure(self, figure: Figure, targets: ThemeTargets) -> None:
        super().apply_figure(figure, targets)
        if targets.plot_footer_line:
            targets.plot_footer_line.set(**self.properties)

    def blank_figure(self, figure: Figure, targets: ThemeTargets) -> None:
        super().blank_figure(figure, targets)
        if targets.plot_footer_line:
            targets.plot_footer_line.set_visible(False)


class line(
    axis_line, axis_ticks, panel_grid, legend_axis_line, plot_footer_line
):
    """
    All line elements

    Parameters
    ----------
    theme_element : element_line
    """

    @property
    def rcParams(self) -> dict[RcKeyType, Any]:
        rcParams = super().rcParams
        color = self.properties.get("color")
        linewidth = self.properties.get("linewidth")
        linestyle = self.properties.get("linestyle")
        d = {}

        if color:
            d["axes.edgecolor"] = color
            d["xtick.color"] = color
            d["ytick.color"] = color
            d["grid.color"] = color
        if linewidth:
            d["axes.linewidth"] = linewidth
            d["xtick.major.width"] = linewidth
            d["xtick.minor.width"] = linewidth
            d["ytick.major.width"] = linewidth
            d["ytick.minor.width"] = linewidth
            d["grid.linewidth"] = linewidth
        if linestyle:
            d["grid.linestyle"] = linestyle

        rcParams.update(d)
        return rcParams


# element_rect themeables


class legend_key(MixinSequenceOfValues):
    """
    Legend key background

    Parameters
    ----------
    theme_element : element_rect
    """

    def apply_figure(self, figure: Figure, targets: ThemeTargets) -> None:
        super().apply_figure(figure, targets)
        properties = self.properties
        edgecolor = properties.get("edgecolor", None)

        if isinstance(self, rect) and edgecolor:
            del properties["edgecolor"]

        # Prevent invisible strokes from having any effect
        if edgecolor in ("none", "None"):
            properties["linewidth"] = 0

        rects = [da.patch for da in targets.legend_key]
        self.set(rects, properties)

    def blank_figure(self, figure: Figure, targets: ThemeTargets) -> None:
        super().blank_figure(figure, targets)
        for da in targets.legend_key:
            da.patch.set_visible(False)


class legend_frame(themeable):
    """
    Frame around colorbar

    Parameters
    ----------
    theme_element : element_rect
    """

    def apply_figure(self, figure: Figure, targets: ThemeTargets) -> None:
        super().apply_figure(figure, targets)
        if rect := targets.legend_frame:
            rect.set(**self._get_properties(omit=("facecolor",)))

    def blank_figure(self, figure: Figure, targets: ThemeTargets) -> None:
        super().blank_figure(figure, targets)
        if rect := targets.legend_frame:
            rect.set_visible(False)


class legend_background(themeable):
    """
    Legend background

    Parameters
    ----------
    theme_element : element_rect
    """

    def apply_figure(self, figure: Figure, targets: ThemeTargets) -> None:
        super().apply_figure(figure, targets)
        # anchored offset box
        if legends := targets.legends:
            properties = self.properties

            # Prevent invisible strokes from having any effect
            if properties.get("edgecolor") in ("none", "None"):
                properties["linewidth"] = 0

            for aob in legends.boxes:
                aob.patch.set(**properties)
                if properties:
                    aob._drawFrame = True  # type: ignore
                    # some small sensible padding
                    if not aob.pad:
                        aob.pad = 0.2

    def blank_figure(self, figure: Figure, targets: ThemeTargets) -> None:
        super().blank_figure(figure, targets)
        if legends := targets.legends:
            for aob in legends.boxes:
                aob.patch.set_visible(False)


class legend_box_background(themeable):
    """
    Legend box background

    Parameters
    ----------
    theme_element : element_rect

    Notes
    -----
    Not Implemented. We would have to place the outermost
    VPacker/HPacker boxes that hold the individual legends
    onto an object that has a patch.
    """


class panel_background(legend_key):
    """
    Panel background

    Parameters
    ----------
    theme_element : element_rect
    """

    def apply_figure(self, figure: Figure, targets: ThemeTargets) -> None:
        super().apply_figure(figure, targets)

    def apply_ax(self, ax: Axes) -> None:
        super().apply_ax(ax)
        d = blend_alpha(self.properties, "facecolor")
        d["edgecolor"] = "none"
        d["linewidth"] = 0
        ax.patch.set(**d)

    def blank_ax(self, ax: Axes) -> None:
        super().blank_ax(ax)
        ax.patch.set_visible(False)


class panel_border(MixinSequenceOfValues):
    """
    Panel border

    Parameters
    ----------
    theme_element : element_rect
    """

    def apply_figure(self, figure: Figure, targets: ThemeTargets) -> None:
        super().apply_figure(figure, targets)
        if not (rects := targets.panel_border):
            return

        d = blend_alpha(self._get_properties(omit=("facecolor",)), "edgecolor")

        with suppress(KeyError):
            if d["edgecolor"] == "none" or d["size"] == 0:
                return

        self.set(rects, d)

    def blank_figure(self, figure: Figure, targets: ThemeTargets) -> None:
        super().blank_figure(figure, targets)
        for rect in targets.panel_border:
            rect.set_visible(False)


class plot_background(themeable):
    """
    Plot background

    Parameters
    ----------
    theme_element : element_rect
    """

    def apply_figure(self, figure: Figure, targets: ThemeTargets) -> None:
        super().apply_figure(figure, targets)
        if targets.plot_background:
            targets.plot_background.set(**self.properties)

    def blank_figure(self, figure: Figure, targets: ThemeTargets) -> None:
        super().blank_figure(figure, targets)
        if targets.plot_background:
            targets.plot_background.set_visible(False)


class plot_footer_background(themeable):
    """
    Footer background

    The background is placed across the entire with of the plot,
    or the composition. And the height is determined by the height
    of the footer including the top and bottom margin.

    Parameters
    ----------
    theme_element : element_rect
    """

    def apply_figure(self, figure: Figure, targets: ThemeTargets) -> None:
        super().apply_figure(figure, targets)
        if targets.plot_footer_background:
            props = self.properties
            props["linewidth"] = 0
            props["edgecolor"] = "none"
            targets.plot_footer_background.set(**props)

    def blank_figure(self, figure: Figure, targets: ThemeTargets) -> None:
        super().blank_figure(figure, targets)
        if targets.plot_footer_background:
            targets.plot_footer_background.set_visible(False)


class strip_background_x(MixinSequenceOfValues):
    """
    Horizontal facet label background

    Parameters
    ----------
    theme_element : element_rect
    """

    def apply_figure(self, figure: Figure, targets: ThemeTargets) -> None:
        super().apply_figure(figure, targets)
        if bboxes := targets.strip_background_x:
            self.set(bboxes)

    def blank_figure(self, figure: Figure, targets: ThemeTargets) -> None:
        super().blank_figure(figure, targets)
        for rect in targets.strip_background_x:
            rect.set_visible(False)


class strip_background_y(MixinSequenceOfValues):
    """
    Vertical facet label background

    Parameters
    ----------
    theme_element : element_rect
    """

    def apply_figure(self, figure: Figure, targets: ThemeTargets) -> None:
        super().apply_figure(figure, targets)
        if bboxes := targets.strip_background_y:
            self.set(bboxes)

    def blank_figure(self, figure: Figure, targets: ThemeTargets) -> None:
        super().blank_figure(figure, targets)
        for rect in targets.strip_background_y:
            rect.set_visible(False)


class strip_background(strip_background_x, strip_background_y):
    """
    Facet label background

    Parameters
    ----------
    theme_element : element_rect
    """


class rect(
    legend_frame,
    legend_background,
    panel_background,
    panel_border,
    plot_background,
    plot_footer_background,
    strip_background,
):
    """
    All rectangle elements

    Parameters
    ----------
    theme_element : element_rect
    """


# themeables with scalar values


class axis_ticks_length_major_x(themeable):
    """
    x-axis major-tick length

    Parameters
    ----------
    theme_element : float | complex
        Value in points. A negative value creates the ticks
        inside the plot panel. A complex value (e.g. `3j`)
        creates ticks that span both in and out of the panel.
    """

    def apply_ax(self, ax: Axes) -> None:
        super().apply_ax(ax)
        if isinstance(ax, PolarAxes):
            return
        for axis in (ax.xaxis, getattr(ax, "sec_xaxis", None)):
            if axis is None:
                continue
            value: float | complex = self.properties["value"]

            try:
                tick = axis.get_major_ticks()[0]
                visible = (
                    tick.tick1line.get_visible()
                    or tick.tick2line.get_visible()
                )
            except IndexError:
                value = 0
            else:
                if not visible:
                    value = 0

            if isinstance(value, (float, int)):
                tickdir = "in" if value < 0 else "out"
            else:
                tickdir = "inout"

            axis.set_tick_params(
                which="major", length=abs(value), tickdir=tickdir
            )


class axis_ticks_length_major_y(themeable):
    """
    y-axis major-tick length

    Parameters
    ----------
    theme_element : float | complex
        Value in points. A negative value creates the ticks
        inside the plot panel. A complex value (e.g. `3j`)
        creates ticks that span both in and out of the panel.
    """

    def apply_ax(self, ax: Axes) -> None:
        super().apply_ax(ax)
        if isinstance(ax, PolarAxes):
            return
        for axis in (ax.yaxis, getattr(ax, "sec_yaxis", None)):
            if axis is None:
                continue
            value: float | complex = self.properties["value"]

            try:
                tick = axis.get_major_ticks()[0]
                visible = (
                    tick.tick1line.get_visible()
                    or tick.tick2line.get_visible()
                )
            except IndexError:
                value = 0
            else:
                if not visible:
                    value = 0

            if isinstance(value, (float, int)):
                tickdir = "in" if value < 0 else "out"
            else:
                tickdir = "inout"

            axis.set_tick_params(
                which="major", length=abs(value), tickdir=tickdir
            )


class axis_ticks_length_major_theta(themeable):
    """
    theta-axis major-tick length

    Applies uniformly to whichever theta boundary is active — unlike
    `axis_ticks_major_theta_outside`/`_inside`, length was never split
    by boundary even for the cartesian `axis_ticks_length_major_x`.

    Parameters
    ----------
    theme_element : float | complex
        Value in points. A negative value creates the ticks
        inside the plot panel. A complex value (e.g. `3j`)
        creates ticks that span both in and out of the panel.
    """

    def apply_ax(self, ax: Axes) -> None:
        super().apply_ax(ax)
        value: float | complex = self.properties["value"]
        if isinstance(value, (float, int)):
            tickdir = "in" if value < 0 else "out"
        else:
            tickdir = "inout"
        for side in ("theta_inside", "theta_outside"):
            if (axis := axis_at(ax, side)) is not None:
                axis.set_tick_params(
                    which="major", length=abs(value), tickdir=tickdir
                )


class axis_ticks_length_major_r(themeable):
    """
    r-axis major-tick length

    Applies uniformly to whichever r boundary is active — unlike
    `axis_ticks_major_r_start`/`_end`, length was never split
    by boundary even for the cartesian `axis_ticks_length_major_y`.

    Parameters
    ----------
    theme_element : float | complex
        Value in points. A negative value creates the ticks
        inside the plot panel. A complex value (e.g. `3j`)
        creates ticks that span both in and out of the panel.
    """

    def apply_ax(self, ax: Axes) -> None:
        super().apply_ax(ax)
        value: float | complex = self.properties["value"]
        if isinstance(value, (float, int)):
            tickdir = "in" if value < 0 else "out"
        else:
            tickdir = "inout"
        for side in ("r_start", "r_end"):
            if (axis := axis_at(ax, side)) is not None:
                axis.set_tick_params(
                    which="major", length=abs(value), tickdir=tickdir
                )


class axis_ticks_length_major(
    axis_ticks_length_major_x,
    axis_ticks_length_major_y,
    axis_ticks_length_major_theta,
    axis_ticks_length_major_r,
):
    """
    Axis major-tick length

    Parameters
    ----------
    theme_element : float
        Value in points. A negative value creates the ticks
        inside the plot panel. A complex value (e.g. `3j`)
        creates ticks that span both in and out of the panel.
    """


class axis_ticks_length_minor_x(themeable):
    """
    x-axis minor-tick length

    Parameters
    ----------
    theme_element : float | complex
        Value in points. A negative value creates the ticks
        inside the plot panel. A complex value (e.g. `3j`)
        creates ticks that span both in and out of the panel.
    """

    def apply_ax(self, ax: Axes) -> None:
        super().apply_ax(ax)
        if isinstance(ax, PolarAxes):
            return
        value: float | complex = self.properties["value"]

        if isinstance(value, (float, int)):
            tickdir = "in" if value < 0 else "out"
        else:
            tickdir = "inout"

        for axis in (ax.xaxis, getattr(ax, "sec_xaxis", None)):
            if axis is None:
                continue
            axis.set_tick_params(
                which="minor", length=abs(value), tickdir=tickdir
            )


class axis_ticks_length_minor_y(themeable):
    """
    x-axis minor-tick length

    Parameters
    ----------
    theme_element : float | complex
        Value in points. A negative value creates the ticks
        inside the plot panel. A complex value (e.g. `3j`)
        creates ticks that span both in and out of the panel.
    """

    def apply_ax(self, ax: Axes) -> None:
        super().apply_ax(ax)
        if isinstance(ax, PolarAxes):
            return
        value: float | complex = self.properties["value"]

        if isinstance(value, (float, int)):
            tickdir = "in" if value < 0 else "out"
        else:
            tickdir = "inout"

        for axis in (ax.yaxis, getattr(ax, "sec_yaxis", None)):
            if axis is None:
                continue
            axis.set_tick_params(
                which="minor", length=abs(value), tickdir=tickdir
            )


class axis_ticks_length_minor_theta(themeable):
    """
    theta-axis minor-tick length

    Applies uniformly to whichever theta boundary is active — unlike
    `axis_ticks_minor_theta_outside`/`_inside`, length was never split
    by boundary even for the cartesian `axis_ticks_length_minor_x`.

    Parameters
    ----------
    theme_element : float | complex
        Value in points. A negative value creates the ticks
        inside the plot panel. A complex value (e.g. `3j`)
        creates ticks that span both in and out of the panel.
    """

    def apply_ax(self, ax: Axes) -> None:
        super().apply_ax(ax)
        value: float | complex = self.properties["value"]
        if isinstance(value, (float, int)):
            tickdir = "in" if value < 0 else "out"
        else:
            tickdir = "inout"
        for side in ("theta_inside", "theta_outside"):
            if (axis := axis_at(ax, side)) is not None:
                axis.set_tick_params(
                    which="minor", length=abs(value), tickdir=tickdir
                )


class axis_ticks_length_minor_r(themeable):
    """
    r-axis minor-tick length

    Applies uniformly to whichever r boundary is active — unlike
    `axis_ticks_minor_r_start`/`_end`, length was never split
    by boundary even for the cartesian `axis_ticks_length_minor_y`.

    Parameters
    ----------
    theme_element : float | complex
        Value in points. A negative value creates the ticks
        inside the plot panel. A complex value (e.g. `3j`)
        creates ticks that span both in and out of the panel.
    """

    def apply_ax(self, ax: Axes) -> None:
        super().apply_ax(ax)
        value: float | complex = self.properties["value"]
        if isinstance(value, (float, int)):
            tickdir = "in" if value < 0 else "out"
        else:
            tickdir = "inout"
        for side in ("r_start", "r_end"):
            if (axis := axis_at(ax, side)) is not None:
                axis.set_tick_params(
                    which="minor", length=abs(value), tickdir=tickdir
                )


class axis_ticks_length_minor(
    axis_ticks_length_minor_x,
    axis_ticks_length_minor_y,
    axis_ticks_length_minor_theta,
    axis_ticks_length_minor_r,
):
    """
    Axis minor-tick length

    Parameters
    ----------
    theme_element : float | complex
        Value in points. A negative value creates the ticks
        inside the plot panel. A complex value (e.g. `3j`)
        creates ticks that span both in and out of the panel.
    """


class axis_ticks_length(axis_ticks_length_major, axis_ticks_length_minor):
    """
    Axis tick length

    Parameters
    ----------
    theme_element : float | complex
        Value in points. A negative value creates the ticks
        inside the plot panel. A complex value (e.g. `3j`)
        creates ticks that span both in and out of the panel.
    """


class panel_spacing_x(themeable):
    """
    Horizontal spacing between the facet panels

    Parameters
    ----------
    theme_element : float
        Size as a fraction of the figure width.
    """


class panel_spacing_y(themeable):
    """
    Vertical spacing between the facet panels

    Parameters
    ----------
    theme_element : float
        Size as a fraction of the figure width.

    Notes
    -----
    It is deliberate to have the vertical spacing be a fraction of
    the width. That means that when
    [](`~plotnine.theme.themeables.panel_spacing_x`) is the
    equal [](`~plotnine.theme.themeables.panel_spacing_x`),
    the spaces in both directions will be equal.
    """


class panel_spacing(panel_spacing_x, panel_spacing_y):
    """
    Spacing between the facet panels

    Parameters
    ----------
    theme_element : float
        Size as a fraction of the figure's dimension.
    """


# TODO: Distinct margins in all four directions
class plot_margin_left(themeable):
    """
    Plot Margin on the left

    Parameters
    ----------
    theme_element : float
        Must be in the [0, 1] range. It is specified
        as a fraction of the figure width and figure
        height.
    """


class plot_margin_right(themeable):
    """
    Plot Margin on the right

    Parameters
    ----------
    theme_element : float
        Must be in the [0, 1] range. It is specified
        as a fraction of the figure width and figure
        height.
    """


class plot_margin_top(themeable):
    """
    Plot Margin at the top

    Parameters
    ----------
    theme_element : float
        Must be in the [0, 1] range. It is specified
        as a fraction of the figure width and figure
        height.
    """


class plot_margin_bottom(themeable):
    """
    Plot Margin at the bottom

    Parameters
    ----------
    theme_element : float
        Must be in the [0, 1] range. It is specified
        as a fraction of the figure width and figure
        height.
    """


class plot_margin(
    plot_margin_left, plot_margin_right, plot_margin_top, plot_margin_bottom
):
    """
    Plot Margin

    Parameters
    ----------
    theme_element : float
        Must be in the [0, 1] range. It is specified
        as a fraction of the figure width and figure
        height.
    """


class panel_ontop(themeable):
    """
    Place panel background & gridlines over/under the data layers

    Parameters
    ----------
    theme_element : bool
        Default is False.
    """

    def apply_ax(self, ax: Axes) -> None:
        super().apply_ax(ax)
        ax.set_axisbelow(not self.properties["value"])


class aspect_ratio(themeable):
    """
    Aspect ratio of the panel(s)

    Parameters
    ----------
    theme_element : float
        `panel_height / panel_width`

    Notes
    -----
    For a fixed relationship between the `x` and `y` scales,
    use [](`~plotnine.coords.coord_fixed`).
    """


class dpi(themeable):
    """
    DPI with which to draw/save the figure

    Parameters
    ----------
    theme_element : int
    """

    # fig.set_dpi does not work
    # https://github.com/matplotlib/matplotlib/issues/24644

    @property
    def rcParams(self) -> dict[RcKeyType, Any]:
        rcParams = super().rcParams
        rcParams["figure.dpi"] = self.properties["value"]
        return rcParams


class figure_format(themeable):
    """
    Preferred output format for a figure

    Parameters
    ----------
    theme_element :
        Format such as `png`, `svg`, `pdf`, or `retina`. Notebook display
        supports PNG, JPEG, SVG, PDF, and retina PNG. Saved files also support
        formats provided by the selected backend. Retina PNG uses twice the
        theme DPI.

    Notes
    -----
    An explicit save format takes priority over the filename suffix, which
    takes priority over this preference. A `.png` suffix retains a `retina`
    preference; pass `format="png"` for ordinary resolution. Without a theme
    preference, notebook display uses the global option, then IPython's
    setting.

    The figure's theme determines the format for all its plots, insets, and
    guides. Set a composition's preference through
    [](`~plotnine.composition.plot_annotation`) or broadcast it with `&`.
    """


class figure_size(themeable):
    """
    Figure size in inches

    Parameters
    ----------
    theme_element : tuple
        (width, height) in inches
    """

    def apply_figure(self, figure: Figure, targets: ThemeTargets) -> None:
        figure.set_size_inches(self.properties["value"])


class legend_box(themeable):
    """
    How to box up multiple legends

    Parameters
    ----------
    theme_element : Literal["vertical", "horizontal"]
        Whether to stack up the legends vertically or
        horizontally.
    """


class legend_box_margin(themeable):
    """
    Padding between the legends and the box

    Parameters
    ----------
    theme_element : int
        Value in points.
    """


class legend_box_just(themeable):
    """
    Justification of guide boxes

    Parameters
    ----------
    theme_element : Literal["left", "right", "center", "top", "bottom", \
                    "baseline"], default=None
        If `None`, the value that will apply depends on
        [](`~plotnine.theme.themeables.legend_box`).
    """


class legend_justification_right(themeable):
    """
    Justification of legends placed on the right

    Parameters
    ----------
    theme_element : Literal["bottom", "center", "top"] | float
        How to justify the entire group with 1 or more guides. i.e. How
        to slide the legend along the right column.
        If a float, it should be in the range `[0, 1]`, where
        `0` is `"bottom"` and `1` is `"top"`.
    """


class legend_justification_left(themeable):
    """
    Justification of legends placed on the left

    Parameters
    ----------
    theme_element : Literal["bottom", "center", "top"] | float
        How to justify the entire group with 1 or more guides. i.e. How
        to slide the legend along the left column.
        If a float, it should be in the range `[0, 1]`, where
        `0` is `"bottom"` and `1` is `"top"`.
    """


class legend_justification_top(themeable):
    """
    Justification of legends placed at the top

    Parameters
    ----------
    theme_element : Literal["left", "center", "right"] | float
        How to justify the entire group with 1 or more guides. i.e. How
        to slide the legend along the top row.
        If a float, it should be in the range `[0, 1]`, where
        `0` is `"left"` and `1` is `"right"`.
    """


class legend_justification_bottom(themeable):
    """
    Justification of legends placed at the bottom

    Parameters
    ----------
    theme_element : Literal["left", "center", "right"] | float
        How to justify the entire group with 1 or more guides. i.e. How
        to slide the legend along the bottom row.
        If a float, it should be in the range `[0, 1]`, where
        `0` is `"left"` and `1` is `"right"`.
    """


class legend_justification_inside(themeable):
    """
    Justification of legends placed inside the axes

    Parameters
    ----------
    theme_element : Literal["left", "right", "center", "top", "bottom"] | \
                    float | tuple[float, float]
        How to justify the entire group with 1 or more guides. i.e. What
        point of the legend box to place at the destination point in the
        panels area.

        If a float, it should be in the range `[0, 1]`, and it implies the
        horizontal part and with the vertical part fixed at `0.5`.

        Therefore a float value of `0.8` equivalent to a tuple value of
        `(0.8, 0.5)`.
    """


class legend_justification(
    legend_justification_right,
    legend_justification_left,
    legend_justification_top,
    legend_justification_bottom,
    legend_justification_inside,
):
    """
    Justification of any legend

    Parameters
    ----------
    theme_element : Literal["left", "right", "center", "top", "bottom"] | \
                    float | tuple[float, float]
        How to justify the entire group with 1 or more guides.
    """


class legend_direction(themeable):
    """
    Layout items in the legend

    Parameters
    ----------
    theme_element : Literal["vertical", "horizontal"]
        Vertically or horizontally
    """


class legend_key_width(themeable):
    """
    Legend key background width

    Parameters
    ----------
    theme_element : float
        Value in points
    """


class legend_key_height(themeable):
    """
    Legend key background height

    Parameters
    ----------
    theme_element : float
        Value in points.
    """


class legend_key_size(legend_key_width, legend_key_height):
    """
    Legend key background width and height

    Parameters
    ----------
    theme_element : float
        Value in points.
    """


class legend_ticks_length(themeable):
    """
    Length of ticks in the legend

    Parameters
    ----------
    theme_element : float
        A good value should be in the range `[0, 0.5]`.
    """


class legend_margin(themeable):
    """
    Padding between the legend and the inner box

    Parameters
    ----------
    theme_element : float
        Value in points
    """


class legend_box_spacing(themeable):
    """
    Spacing between the legend and the plotting area

    Parameters
    ----------
    theme_element : float
        Value in points.
    """


class legend_spacing(themeable):
    """
    Spacing between two adjacent legends

    Parameters
    ----------
    theme_element : float
        Value in points.
    """


class legend_position_inside(themeable):
    """
    Location of legend

    Parameters
    ----------
    theme_element : tuple[float, float]
        Where to place legends that are inside the panels / facets area.
        The values should be in the range `[0, 1]`. The default is to
        put it in the center (`(.5, .5)`) of the panels area.
    """


class legend_position(legend_position_inside):
    """
    Location of legend

    Parameters
    ----------
    theme_element : Literal["right", "left", "top", "bottom", "inside"] | \
                    tuple[float, float] | Literal["none"]
        Where to put the legend. Along the edge or inside the panels.

        If "inside", the default location is
        [](:class:`~plotnine.themes.themeable.legend_position_inside`).

        A tuple of values implies "inside" the panels at those exact values,
        which should be in the range `[0, 1]` within the panels area.

        A value of `"none"` turns off the legend.
    """


class legend_title_position(themeable):
    """
    Position of legend title

    Parameters
    ----------
    theme_element : Literal["top", "bottom", "left", "right"] | None
        Position of the legend title. The default depends on the position
        of the legend.
    """


class legend_text_position(themeable):
    """
    Position of the legend text

    Alignment of legend title

    Parameters
    ----------
    theme_element : Literal["top", "bottom", "left", "right"] | \
                    Sequence[Literal["top", "bottom"]] | \
                    Sequence[Literal["left", "right"]] | \
                    Literal["top-bottom", "bottom-top"] | \
                    Literal["left-right", "right-left"] | \
                    None
        Position of the legend key text.
        It must be compatible with the position of the legend e.g.
        when the legend is at the top or bottom, text can only be top
        or bottom as well.
        The default depends on the position of the legend.
        Use a sequence to specify the position of each text, or
        hyphenated values like `"left-right"` to alternate the position.

    Notes
    -----
    Sequences and alternation only works well for colorbars.
    """


class legend_key_spacing_x(themeable):
    """
    Horizontal spacing between two entries in a legend

    Parameters
    ----------
    theme_element : int
        Size in points
    """


class legend_key_spacing_y(themeable):
    """
    Vertical spacing between two entries in a legend

    Parameters
    ----------
    theme_element : int
        Size in points
    """


class legend_key_spacing(legend_key_spacing_x, legend_key_spacing_y):
    """
    Spacing between two entries in a legend

    Parameters
    ----------
    theme_element : int
        Size in points
    """


class strip_align_x(themeable):
    """
    Vertical alignment of the strip & its background w.r.t the panel border

    Parameters
    ----------
    theme_element : float
        Value as a proportion of the strip size. A good value
        should be the range `[-1, 0.5]`. A negative value
        puts the strip inside the axes. A positive value creates
        a margin between the strip and the axes. `0` puts the
        strip on top of the panels.
    """


class strip_align_y(themeable):
    """
    Horizontal alignment of the strip & its background w.r.t the panel border

    Parameters
    ----------
    theme_element : float
        Value as a proportion of the strip size. A good value
        should be the range `[-1, 0.5]`. A negative value
        puts the strip inside the axes. A positive value creates
        a margin between the strip and the axes. `0` puts the
        strip exactly beside the panels.
    """


class strip_align(strip_align_x, strip_align_y):
    """
    Alignment of the strip & its background w.r.t the panel border

    Parameters
    ----------
    theme_element : float
        Value as a proportion of the strip text size. A good value
        should be the range `[-1, 0.5]`. A negative value
        puts the strip inside the axes and a positive value
        creates a space between the strip and the axes.
    """


class strip_switch_pad_x(themeable):
    """
    Space between an x-axis and a strip placed beyond it on the same side

    Parameters
    ----------
    theme_element : float
        Size in points. Only has an effect when
        `strip_placement="outside"` and an axis shares the strip's
        side (top or bottom). Polar panels (`coord_radial`) always draw
        their theta axis on the arc, so the pad applies to them at any
        `strip_placement`.
    """


class strip_switch_pad_y(themeable):
    """
    Space between a y-axis and a strip placed beyond it on the same side

    Parameters
    ----------
    theme_element : float
        Size in points. Only has an effect when
        `strip_placement="outside"` and an axis shares the strip's
        side (left or right). Polar panels (`coord_radial`) always draw
        their r axis on the arc, so the pad applies to them at any
        `strip_placement`.
    """


class strip_switch_pad(strip_switch_pad_x, strip_switch_pad_y):
    """
    Space between an axis and a strip placed beyond it on the same side

    Parameters
    ----------
    theme_element : float
        Size in points. Only has an effect when
        `strip_placement="outside"` and an axis shares the strip's
        side. Polar panels (`coord_radial`) always draw their axes on the
        arc, so the pad applies to them at any `strip_placement`.
    """


class strip_placement(themeable):
    """
    Where a facet strip sits relative to an axis on the same side

    Parameters
    ----------
    theme_element : Literal["inside", "outside"]
        With `"inside"` the strip is next to the panel and the axis
        is beyond the strip. With `"outside"` the axis is next to the
        panel and the strip is beyond the axis. Only has a visible
        effect when a moved axis shares the strip's side.
    """


class svg_usefonts(themeable):
    """
    How to renderer fonts for svg images

    Parameters
    ----------
    theme_element : bool
        If `True`, assume fonts are installed on the machine where
        the SVG will be viewed.

        If `False`, embed characters as paths; this is supported by
        most SVG renderers.

        You should probably set this to `True` if you intend to edit
        the svg file.
    """

    @property
    def rcParams(self) -> dict[RcKeyType, Any]:
        rcParams = super().rcParams

        rcParams["svg.fonttype"] = (
            "none" if self.properties.get("value") else "path"
        )
        return rcParams


# Deprecated


class subplots_adjust(themeable):
    def apply_figure(self, figure: Figure, targets: ThemeTargets) -> None:
        warn(
            "You no longer need to use subplots_adjust to make space for "
            "the legend or text around the panels. This parameter will be "
            "removed in a future version. You can still use 'plot_margin' "
            "'panel_spacing' for your other spacing needs.",
            FutureWarning,
        )


@deprecated_themeable_name
class legend_entry_spacing(legend_key_spacing):
    pass


@deprecated_themeable_name
class legend_entry_spacing_x(legend_key_spacing_x):
    pass


@deprecated_themeable_name
class legend_entry_spacing_y(legend_key_spacing_y):
    pass


class legend_title_align(themeable):
    def __init__(self):
        msg = (
            "Themeable 'legend_title_align' is deprecated. Use the "
            "horizontal and vertical alignment parameters ha & va "
            "of 'element_text' with 'lenged_title'."
        )
        warn(msg, FutureWarning, stacklevel=1)


class axis_ticks_direction_x(themeable):
    """
    x-axis tick direction

    Parameters
    ----------
    theme_element : Literal["in", "out"]
        `in` for ticks inside the panel.
        `out` for ticks outside the panel.
    """

    def __init__(self, theme_element: Literal["in", "out"]):
        msg = (
            f"Themeable '{self.__class__.__name__}' is deprecated and"
            "will be removed in a future version. "
            "Use +ve or -ve values of the axis_ticks_length"
            "to affect the direction of the ticks."
        )
        warn(msg, FutureWarning, stacklevel=1)
        super().__init__(theme_element)

    def apply_ax(self, ax: Axes) -> None:
        super().apply_ax(ax)
        ax.xaxis.set_tick_params(
            which="major", tickdir=self.properties["value"]
        )


class axis_ticks_direction_y(themeable):
    """
    y-axis tick direction

    Parameters
    ----------
    theme_element : Literal["in", "out"]
        `in` for ticks inside the panel.
        `out` for ticks outside the panel.
    """

    def __init__(self, theme_element: Literal["in", "out"]):
        msg = (
            f"Themeable '{self.__class__.__name__}' is deprecated and"
            "will be removed in a future version. "
            "Use +ve/-ve/complex values of the axis_ticks_length"
            "to affect the direction of the ticks."
        )
        warn(msg, FutureWarning, stacklevel=1)
        super().__init__(theme_element)

    def apply_ax(self, ax: Axes) -> None:
        super().apply_ax(ax)
        ax.yaxis.set_tick_params(
            which="major", tickdir=self.properties["value"]
        )


class axis_ticks_direction(axis_ticks_direction_x, axis_ticks_direction_y):
    """
    axis tick direction

    Parameters
    ----------
    theme_element : Literal["in", "out"]
        `in` for ticks inside the panel.
        `out` for ticks outside the panel.
    """


class axis_ticks_pad_major_x(themeable):
    """
    x-axis major-tick padding

    Parameters
    ----------
    theme_element : float
        Value in points.
    """

    def apply_ax(self, ax: Axes) -> None:
        super().apply_ax(ax)
        val = self.properties["value"]

        for axis in (ax.xaxis, getattr(ax, "sec_xaxis", None)):
            if axis is None:
                continue
            for t in axis.get_major_ticks():
                visible = (
                    t.tick1line.get_visible() or t.tick2line.get_visible()
                )
                _val = val if visible else 0
                t.set_pad(_val)


class axis_ticks_pad_major_y(themeable):
    """
    y-axis major-tick padding

    Parameters
    ----------
    theme_element : float
        Value in points.

    Note
    ----
    Padding is not applied when the
    [](`~plotnine.theme.themeables.axis_ticks_major_y`) are
    blank, but it does apply when the
    [](`~plotnine.theme.themeables.axis_ticks_length_major_y`)
    is zero.
    """

    def apply_ax(self, ax: Axes) -> None:
        super().apply_ax(ax)
        val = self.properties["value"]

        for axis in (ax.yaxis, getattr(ax, "sec_yaxis", None)):
            if axis is None:
                continue
            for t in axis.get_major_ticks():
                visible = (
                    t.tick1line.get_visible() or t.tick2line.get_visible()
                )
                _val = val if visible else 0
                t.set_pad(_val)


class axis_ticks_pad_major(axis_ticks_pad_major_x, axis_ticks_pad_major_y):
    """
    Axis major-tick padding

    Parameters
    ----------
    theme_element : float
        Value in points.

    Note
    ----
    Padding is not applied when the
    [](`~plotnine.theme.themeables.axis_ticks_major`) are blank,
    but it does apply when the
    [](`~plotnine.theme.themeables.axis_ticks_length_major`) is zero.
    """


class axis_ticks_pad_minor_x(themeable):
    """
    x-axis minor-tick padding

    Parameters
    ----------
    theme_element : float

    Note
    ----
    Padding is not applied when the
    [](`~plotnine.theme.themeables.axis_ticks_minor_x`) are
    blank, but it does apply when the
    [](`~plotnine.theme.themeables.axis_ticks_length_minor_x`) is zero.
    """

    def apply_ax(self, ax: Axes) -> None:
        super().apply_ax(ax)
        val = self.properties["value"]

        for axis in (ax.xaxis, getattr(ax, "sec_xaxis", None)):
            if axis is None:
                continue
            for t in axis.get_minor_ticks():
                visible = (
                    t.tick1line.get_visible() or t.tick2line.get_visible()
                )
                _val = val if visible else 0
                t.set_pad(_val)


class axis_ticks_pad_minor_y(themeable):
    """
    y-axis minor-tick padding

    Parameters
    ----------
    theme_element : float

    Note
    ----
    Padding is not applied when the
    [](`~plotnine.theme.themeables.axis_ticks_minor_y`) are
    blank, but it does apply when the
    [](`~plotnine.theme.themeables.axis_ticks_length_minor_y`)
    is zero.
    """

    def apply_ax(self, ax: Axes) -> None:
        super().apply_ax(ax)
        val = self.properties["value"]

        for axis in (ax.yaxis, getattr(ax, "sec_yaxis", None)):
            if axis is None:
                continue
            for t in axis.get_minor_ticks():
                visible = (
                    t.tick1line.get_visible() or t.tick2line.get_visible()
                )
                _val = val if visible else 0
                t.set_pad(_val)


class axis_ticks_pad_minor(axis_ticks_pad_minor_x, axis_ticks_pad_minor_y):
    """
    Axis minor-tick padding

    Parameters
    ----------
    theme_element : float

    Note
    ----
    Padding is not applied when the
    [](`~plotnine.theme.themeables.axis_ticks_minor`) are
    blank, but it does apply when the
    [](`~plotnine.theme.themeables.axis_ticks_length_minor`) is zero.
    """


class axis_ticks_pad(axis_ticks_pad_major, axis_ticks_pad_minor):
    """
    Axis tick padding

    Parameters
    ----------
    theme_element : float
        Value in points.

    Note
    ----
    Padding is not applied when the
    [](`~plotnine.theme.themeables.axis_ticks`) are blank,
    but it does apply when the
    [](`~plotnine.theme.themeables.axis_ticks_length`) is zero.
    """

    def __init__(self, theme_element: float):
        x = theme_element
        msg = (
            f"Themeable '{self.__class__.__name__}' is deprecated and"
            "will be removed in a future version. "
            "Use the margin parameter of axis_text. e.g.\n"
            f"axis_text_x(margin={{'t': {x}}})\n"
            f"axis_text_y(margin={{'r': {x}}})\n"
            f"axis_text(margin={{'t': {x}, 'r': {x}}})"
        )
        warn(msg, FutureWarning, stacklevel=1)
        super().__init__(theme_element)
