"""Screen-space sketch graphics drawn directly by the OCCT viewer."""
from itertools import cycle, islice

from OCP import Graphic3d as gl
from OCP.Aspect import Aspect_IS_SOLID, Aspect_TOL_SOLID, Aspect_TOTP_LEFT_LOWER
from OCP.Font import Font_FA_Bold
from OCP.gp import gp_Pnt

from ..viewport.appearance import occt_color


def line_aspect(colour, width=1, dash=None):
    """OCCT's 16-bit stipple mask starts at the low bit, one bit per pixel."""
    aspect = gl.Graphic3d_AspectLine3d(occt_color(colour), Aspect_TOL_SOLID, width)
    if dash:
        pattern = cycle(i % 2 == 0 for i, length in enumerate(dash) for _ in range(length))
        aspect.SetLinePattern(sum(1 << bit for bit, on in enumerate(islice(pattern, 16)) if on))
    return aspect


class Painter:
    """One non-selectable presentation in the view's top layer."""

    def __init__(self, frame):
        self.frame = frame
        self._structure = None

    def clear(self):
        if self._structure is not None:
            self._structure.Erase()
            self._structure.Remove()
            self._structure = None

    def _group(self, aspect):
        if self._structure is None:
            self._height = self.frame.winfo_height()
            manager = self.frame.context.CurrentViewer().StructureManager()
            self._structure = gl.Graphic3d_Structure(manager)
            # Screen-sized labels must never contribute to model fit or depth.
            self._structure.SetInfiniteState(True)
            self._structure.SetZLayer(gl.Graphic3d_ZLayerId_TopOSD)
            self._structure.SetTransformPersistence(gl.Graphic3d_TransformPers(
                gl.Graphic3d_TMF_2d, Aspect_TOTP_LEFT_LOWER))
        group = self._structure.NewGroup()
        group.SetGroupPrimitivesAspect(aspect)
        return group

    def line(self, points, colour, width=1, dash=None):
        if len(points) < 2:
            return
        group = self._group(line_aspect(colour, width, dash))
        array = gl.Graphic3d_ArrayOfPolylines(len(points))
        for x, y in points:
            array.AddVertex(x, self._height-y, 0.)
        # OpenGl_Group hides the convenient array overload in the Python bindings.
        gl.Graphic3d_Group.AddPrimitiveArray(group, array)

    def fill(self, points, colour):
        if len(points) < 3:
            return
        aspect = gl.Graphic3d_AspectFillArea3d()
        aspect.SetInteriorStyle(Aspect_IS_SOLID)
        aspect.SetInteriorColor(occt_color(colour))
        aspect.SetShadingModel(gl.Graphic3d_TypeOfShadingModel_Unlit)
        aspect.SetEdgeOff()
        group = self._group(aspect)
        array = gl.Graphic3d_ArrayOfTriangles(len(points), 3*(len(points)-2))
        for x, y in points:
            array.AddVertex(x, self._height-y, 0.)
        for i in range(2, len(points)):
            array.AddTriangleEdges(1, i, i+1)
        gl.Graphic3d_Group.AddPrimitiveArray(group, array)

    def text(self, x, y, text, colour, font):
        if not text:
            return
        family, size, *styles = font
        height = -size if size < 0 else self.frame.winfo_fpixels(f"{size}p")
        aspect = gl.Graphic3d_AspectText3d()
        aspect.SetFont(family)
        if "bold" in styles:
            aspect.SetTextFontAspect(Font_FA_Bold)
        aspect.SetColor(occt_color(colour))
        group = self._group(aspect)
        label = gl.Graphic3d_Text(height)
        label.SetText(text)
        label.SetPosition(gp_Pnt(x, self._height-y, 0.))
        label.SetHorizontalAlignment(gl.Graphic3d_HTA_CENTER)
        label.SetVerticalAlignment(gl.Graphic3d_VTA_CENTER)
        gl.Graphic3d_Group.AddText(group, label)

    def flush(self):
        if self._structure is not None:
            self._structure.Display()
