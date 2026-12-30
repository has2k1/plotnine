from __future__ import annotations

from typing import TYPE_CHECKING

from matplotlib.patheffects import Stroke

from . import MPL_LT_311

if TYPE_CHECKING:
    from matplotlib.backend_bases import GraphicsContextBase, RendererBase
    from matplotlib.collections import PathCollection, PolyCollection
    from matplotlib.patches import Patch
    from matplotlib.path import Path
    from matplotlib.transforms import Transform
    from matplotlib.typing import ColorType


class _VectorHatch(Stroke):
    """
    Hatch opacity shared by the strokes and filled shapes in a pattern
    """

    def draw_path(
        self,
        renderer: RendererBase,
        gc: GraphicsContextBase,
        tpath: Path,
        affine: Transform,
        rgbFace: ColorType,
    ) -> None:
        """
        Apply opacity to the whole pattern in PDF and SVG exports
        """
        from matplotlib.backends.backend_pdf import RendererPdf
        from matplotlib.backends.backend_svg import RendererSVG

        # Mixed-mode exports switch to Agg for rasterised layers.
        active = getattr(renderer, "_renderer", renderer)
        if isinstance(active, (RendererPdf, RendererSVG)):
            super().draw_path(renderer, gc, tpath, affine, rgbFace)
        else:
            renderer.draw_path(gc, tpath, affine, rgbFace)


def set_hatch_colour(
    overlay: Patch | PathCollection | PolyCollection,
    colour: tuple[float, float, float, float],
) -> None:
    """
    Set the colour and opacity of a hatch independently of its outline

    Parameters
    ----------
    overlay :
        Artist that draws the pattern over the polygon or legend key.
    colour :
        Resolved RGBA colour of the hatch.
    """
    if MPL_LT_311:
        overlay.set_edgecolor(colour)
    else:
        overlay.set_hatchcolor(colour)

    # PDF ignores the hatch colour's alpha and SVG applies it only to
    # strokes. Use an opaque pattern so its strokes receive alpha once.
    r, g, b, alpha = colour
    if alpha < 1:
        overlay.set_path_effects(
            [_VectorHatch(alpha=alpha, hatch_color=(r, g, b, 1))]
        )
