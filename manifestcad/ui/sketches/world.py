"""Persistent, non-selectable sketch strokes on the model's sketch plane."""
from copy import deepcopy
from math import atan2, ceil, cos, dist, sin, sqrt, tau

from OCP import Graphic3d as gl
from OCP.TopLoc import TopLoc_Datum3D

from ...model_3d.sketches.constraints import points
from .painter import line_aspect


def _arc(start, mid, end, pixel_size):
    """Trace the circular sweep that passes through the middle pick."""
    a, b = mid[0] - start[0], mid[1] - start[1]
    c, d = end[0] - start[0], end[1] - start[1]
    determinant = 2 * (a*d - b*c)
    if not determinant:
        return [start, mid, end]
    x = start[0] + (d*(a*a+b*b) - b*(c*c+d*d)) / determinant
    y = start[1] + (a*(c*c+d*d) - c*(a*a+b*b)) / determinant
    radius = dist(start, (x, y))
    angle = atan2(start[1]-y, start[0]-x)
    sweep = (atan2(end[1]-y, end[0]-x) - angle) % tau
    if determinant < 0:
        sweep -= tau
    # Target 1/8 pixel chord error, bounding memory at extreme magnification.
    steps = min(32768, max(2, ceil(abs(sweep)*sqrt(radius/pixel_size))))
    return [(x + radius*cos(angle + sweep*i/steps), y + radius*sin(angle + sweep*i/steps))
            for i in range(steps+1)]


def outline(entity, nodes, pixel_size):
    if entity["type"] == "rectangle":
        return [nodes[key] for key in ("bl", "br", "tr", "tl", "bl")]
    if entity["type"] == "arc":
        return _arc(nodes["start"], nodes["mid"], nodes["end"], pixel_size)
    return [nodes["start"], nodes["end"]]


def _vertices(entity, pixel_size):
    if entity["type"] == "circle":
        x, y = entity["centre"]
        radius = entity["radius"]
        steps = min(32768, max(16, ceil(tau*sqrt(radius/pixel_size))))
        ring = [(x + radius*cos(tau*i/steps), y + radius*sin(tau*i/steps)) for i in range(steps)]
        return [*ring, ring[0]]
    return outline(entity, points(entity), pixel_size)


class SketchLines:
    def __init__(self, frame, plane):
        self.frame = frame
        self.transform = TopLoc_Datum3D(plane.location.wrapped.Transformation())
        self.structure = None
        self._paths = []
        self._pixel_size = None

    def clear(self):
        if self.structure is not None:
            # Detach from the view before releasing OCCT's native graphics resources.
            self.structure.Erase()
            self.structure.Remove()
            self.structure = None
        self._paths = []
        self._pixel_size = None

    def update(self, paths, pixel_size):
        # OCCT continuously transforms the existing vertices during camera motion.
        # Only refine curves after a significant zoom; stipples remain pixel-sized.
        if paths == self._paths and (self._pixel_size is None or pixel_size >= self._pixel_size/2):
            return
        self.clear()
        if not paths:
            return
        self.structure = gl.Graphic3d_Structure(self.frame.context.CurrentViewer().StructureManager())
        self.structure.SetTransformation(self.transform)
        self.structure.SetZLayer(gl.Graphic3d_ZLayerId_Topmost)
        for entity, colour, width, dash in paths:
            vertices = _vertices(entity, pixel_size)
            array = gl.Graphic3d_ArrayOfPolylines(len(vertices))
            for x, y in vertices:
                array.AddVertex(x, y, 0.)
            group = self.structure.NewGroup()
            group.SetGroupPrimitivesAspect(line_aspect(colour, width, dash))
            gl.Graphic3d_Group.AddPrimitiveArray(group, array)
            if entity["type"] in ("arc", "circle"):
                self._pixel_size = pixel_size
        self.structure.Display()
        self._paths = deepcopy(paths)
