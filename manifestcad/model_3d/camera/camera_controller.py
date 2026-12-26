"""Camera operations shared by desktop tools and direct viewport commands."""
from __future__ import annotations

from contextlib import contextmanager
from time import monotonic
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from build123d import Face, Plane
    from OCP.V3d import V3d_TypeOfOrientation, V3d_View


class CameraController:
    """Control a 3D view in pixel and model coordinates, independently of Tk."""

    TURN_SECONDS = 0.85
    FIT_SECONDS = 0.46
    WHEEL_SECONDS = 0.20

    def __init__(self, view: V3d_View, *, timer=None, on_frame=None):
        self.view = view
        self._timer = timer
        self._on_frame = on_frame
        self._job = None
        self._goal = None
        self._wheel = False

    @property
    def moving(self) -> bool:
        return self._goal is not None

    @property
    def zooming(self) -> bool:
        return self._wheel

    def stop(self) -> None:
        """Leave the view at the displayed pose and discard any outstanding frame."""
        if self._job is not None:
            self._timer.after_cancel(self._job)
            self._job = None
        self._goal = None
        self._wheel = False

    @contextmanager
    def _move(self, seconds: float, *, wheel=False):
        """Let OCCT calculate the exact endpoint without flashing it on screen."""
        from OCP.Graphic3d import Graphic3d_Camera

        # Consecutive notches build on the pending endpoint, so fast scrolling
        # has the same total travel as individual ticks.
        pending = self._goal if wheel and self._wheel else None
        self.stop()
        camera = self.view.Camera()
        start = Graphic3d_Camera(camera)
        immediate = self.view.SetImmediateUpdate(False)
        try:
            if pending is not None:
                camera.Copy(pending)
            yield
            goal = Graphic3d_Camera(camera)
        finally:
            camera.Copy(start)
            self.view.SetImmediateUpdate(immediate)

        if self._timer is None or seconds <= 0:
            camera.Copy(goal)
            self._redraw()
            return

        self._goal = goal
        self._wheel = wheel
        self._job = self._timer.after(12, self._advance, start, monotonic(), seconds)

    def _advance(self, start, started, seconds):
        # A bound callback releases its native camera references after the last frame.
        from OCP.Graphic3d import Graphic3d_Camera

        self._job = None
        camera = self.view.Camera()
        t = (monotonic() - started) / seconds
        if t >= 1:
            camera.Copy(self._goal)
            self._goal = None
            self._wheel = False
        else:
            # Ease in and out along the shortest rotation between camera frames.
            blend = t * t * (3 - 2 * t)
            Graphic3d_Camera.Interpolate_s(start, self._goal, blend, camera)
            self._job = self._timer.after(12, self._advance, start, started, seconds)
        self._redraw()

    def _redraw(self):
        self.view.ZFitAll()
        self.view.Redraw()
        if self._on_frame:
            self._on_frame()

    def restore(self, saved) -> None:
        """Return from sketch mode using the same motion as face alignment."""
        with self._move(self.TURN_SECONDS):
            self.view.Camera().Copy(saved)

    def isometric(self, *, animate=True) -> None:
        from OCP.V3d import V3d_XposYnegZpos

        with self._move(self.TURN_SECONDS if animate else 0):
            self.view.SetProj(V3d_XposYnegZpos)

    def snap_to(self, side: V3d_TypeOfOrientation) -> None:
        """Turn about the current target, keeping the zoom and a predictable roll."""
        from OCP.V3d import V3d
        from OCP.gp import gp_Dir

        normal = V3d.GetProjAxis_s(side)
        with self._move(self.TURN_SECONDS):
            camera = self.view.Camera()
            camera.SetDirection(normal.Reversed())
            # Keep Z upright in elevations. Flip screen up when looking from underneath.
            if normal.Z():
                camera.SetUp(gp_Dir(0, 1 if normal.Z() > 0 else -1, 0))
            else:
                camera.SetUp(gp_Dir(0, 0, 1))

    def fit(self, *, animate=True) -> None:
        with self._move(self.FIT_SECONDS if animate else 0):
            self.view.FitAll(0.15, False)

    def start_orbit(self, x: int, y: int) -> None:
        self.stop()
        self.view.StartRotation(x, y)

    def orbit(self, x: int, y: int) -> None:
        self.view.Rotation(x, y)

    def pan(self, dx: int, dy: int) -> None:
        """Translate in screen pixels, with positive Y pointing down."""
        self.stop()
        self.view.Pan(dx, -dy)

    def zoom_at(self, x: int, y: int, notches: float) -> None:
        # OCCT expects an equivalent pixel drag for the anchored zoom.
        travel = round(notches * 15)
        if travel:
            with self._move(self.WHEEL_SECONDS, wheel=True):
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
        with self._move(self.TURN_SECONDS):
            camera.SetEyeAndCenter(gp_Pnt(*eye), gp_Pnt(*centre))
            camera.SetUp(gp_Dir(*up))
        return True

    def frame_sketch(self, plane: Plane, face: Face | None = None) -> None:
        """Give a sketch its own upright XY view, framing its support when available."""
        with self._move(self.TURN_SECONDS):
            self.view.SetProj(*plane.z_dir)
            self.view.SetUp(*plane.y_dir)
            if face is not None:
                self.view.FitAll(face.bounding_box().wrapped, 0.15, False)
            else:
                self.view.FitAll(0.15, False)
