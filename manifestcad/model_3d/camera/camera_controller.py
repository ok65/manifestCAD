"""Camera operations shared by desktop tools and direct viewport commands."""
from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from build123d import Face, Plane
    from OCP.V3d import V3d_TypeOfOrientation, V3d_View


class CameraController:
    """Control a 3D view in pixel and model coordinates, independently of Tk."""

    def __init__(self, view: V3d_View):
        self.view = view

    def isometric(self) -> None:
        from OCP.V3d import V3d_XposYnegZpos

        self.view.SetProj(V3d_XposYnegZpos)

    def snap_to(self, side: V3d_TypeOfOrientation) -> None:
        """Turn about the current target, keeping the zoom and a predictable roll."""
        from OCP.V3d import V3d
        from OCP.gp import gp_Dir

        normal = V3d.GetProjAxis_s(side)
        camera = self.view.Camera()
        camera.SetDirection(normal.Reversed())
        # Keep Z upright in elevations. Flip screen up when looking from underneath.
        if normal.Z():
            camera.SetUp(gp_Dir(0, 1 if normal.Z() > 0 else -1, 0))
        else:
            camera.SetUp(gp_Dir(0, 0, 1))
        self.view.ZFitAll()
        self.view.Redraw()

    def fit(self) -> None:
        self.view.FitAll(0.15, False)
        self.view.Redraw()

    def start_orbit(self, x: int, y: int) -> None:
        self.view.StartRotation(x, y)

    def orbit(self, x: int, y: int) -> None:
        self.view.Rotation(x, y)

    def pan(self, dx: int, dy: int) -> None:
        """Translate in screen pixels, with positive Y pointing down."""
        self.view.Pan(dx, -dy)

    def zoom_at(self, x: int, y: int, notches: float) -> None:
        # OCCT expects an equivalent pixel drag for the anchored zoom.
        travel = round(notches * 15)
        if travel:
            self.view.StartZoomAtPoint(x, y)
            self.view.ZoomAtPoint(0, 0, travel, 0)

    def normal_to(self, face: Face) -> bool:
        """Look along a planar face's inward direction, keeping the current scale."""
        from build123d import GeomType, Vector
        from OCP.gp import gp_Dir, gp_Pnt

        if face.geom_type != GeomType.PLANE:
            return False

        camera = self.view.Camera()
        normal = face.normal_at().normalized()
        centre = face.center()
        eye = centre + normal * camera.Distance()

        # Project screen up onto the face. Looking straight along the old up
        # direction needs a different axis to avoid a zero-length vector.
        up = Vector(*self.view.Up())
        if abs(up.dot(normal)) > 0.999999:
            up = Vector(0, 1, 0) if abs(normal.Y) < 0.9 else Vector(0, 0, 1)
        up = (up - normal * up.dot(normal)).normalized()
        camera.SetEyeAndCenter(gp_Pnt(*eye), gp_Pnt(*centre))
        camera.SetUp(gp_Dir(*up))
        self.view.ZFitAll()
        self.view.Redraw()
        return True

    def frame_sketch(self, plane: Plane, face: Face | None = None) -> None:
        """Give a sketch its own upright XY view, framing its support when available."""
        self.view.SetProj(*plane.z_dir)
        self.view.SetUp(*plane.y_dir)
        if face is not None:
            self.view.FitAll(face.bounding_box().wrapped, 0.15, False)
        else:
            self.view.FitAll(0.15, False)
        self.view.ZFitAll()
        self.view.Redraw()
