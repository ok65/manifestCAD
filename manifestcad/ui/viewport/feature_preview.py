"""Transient swept volume for the in-viewport extrusion controls."""
from ...model_3d.features.extrusion import extrusion_tool
from ..theme import ACTIVE, ERROR
from .appearance import occt_color, overlay_shape, style_shaded


class FeaturePreview:
    """Show the sweep and highlight the material a cut would remove."""

    def __init__(self, frame, profile, mode, solid):
        self.frame = frame
        self.view = frame.view
        self.profile = profile
        self.cut = mode == "subtract"
        self.solid = solid
        self.colour = ERROR if self.cut else ACTIVE
        self._shape = None
        self._outline = None

    def update(self, signed_depth):
        from OCP.Graphic3d import Graphic3d_ZLayerId_Topmost, Graphic3d_ZLayerId_TopOSD

        direction = "reverse" if signed_depth < 0 else "forward"
        tool = extrusion_tool(self.profile, abs(signed_depth), direction)
        material = tool & self.solid if self.cut else tool
        self._remove()
        if material.solids():
            shape = overlay_shape(material)
            style_shaded(shape)
            shape.SetColor(occt_color(self.colour))
            shape.SetTransparency(0.55)
            # Clear the body's depth buffer so a blind cut's end remains visible.
            shape.SetZLayer(Graphic3d_ZLayerId_Topmost)
            self.frame.display_geometry(shape, material, 1, -1)
            self._shape = shape
        if self.cut:
            # Keep the full reach visible through gaps and beyond the last face.
            outline = overlay_shape(tool)
            outline.SetColor(occt_color(ACTIVE))
            outline.SetWidth(2.0)
            outline.SetZLayer(Graphic3d_ZLayerId_TopOSD)
            self.frame.display_geometry(outline, tool, 0, -1)
            self._outline = outline
        self._redraw()

    def _remove(self):
        for item in (self._shape, self._outline):
            if item is not None:
                self.frame.remove_geometry(item)
        self._shape = self._outline = None

    def _redraw(self):
        self.view.ZFitAll()
        self.view.Redraw()

    def clear(self):
        self._remove()
        self._redraw()
