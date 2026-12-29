"""Tk viewport widget, camera gestures and window lifetime."""
import sys
import tkinter as tk

from ...model_3d import BuildResult, CameraController
from ..radial.radial_menu import RadialMenu
from ..selection.picking import enable_picking, read_selection, redisplay_body
from ..selection.selection_state import SelectionState
from ..theme import FREE
from .appearance import body_shape, occt_color, overlay_shape, refine_curves
from .native_window import create_view
from .measurement_overlay import MeasurementOverlay
from .orientation_cube import create_benchy, create_orientation_cube


CONTROL_MASK = 0x0004  # Tk event.state modifier bit


class TkViewport(tk.Frame):
    """Display a generated body independently of its source document."""

    def __init__(self, parent, *, menu_commands=None):
        if sys.platform != "win32":
            raise RuntimeError("The first Tk viewport requires Windows")

        # OCCT paints the background. Tk erasing it on expose can blank the OpenGL view.
        super().__init__(parent, background="", borderwidth=0, highlightthickness=0)
        self.context, self.view = create_view(self)
        self._curves = {}
        self.camera = CameraController(self.view, timer=self, on_frame=self._camera_frame)
        self.camera.isometric(animate=False)
        self._orientation_cube = create_orientation_cube()
        self._benchy = create_benchy(self._orientation_cube)
        self.measurements = MeasurementOverlay(self.context, self.view)
        self._solid_id = None
        self._body = None
        self._intersector = None
        self.view_mode = "shaded"
        self._profile_ids = {}
        self._pan_start = None
        self._left_press = None
        self.menu = RadialMenu(self, menu_commands) if menu_commands else None
        self.bind("<Escape>", self._escape)
        self.bind("<ButtonPress-3>", self._open_menu)
        self.bind("<Configure>", self._resize)
        self.bind("<Expose>", lambda event: self.view.Redraw())
        self.bind("<Motion>", self._hover)
        self.bind("<Leave>", self._leave)
        self.bind("<ButtonPress-1>", self._start_left)
        self.bind("<Shift-ButtonPress-1>", self._start_pan)
        self.bind("<B1-Motion>", self._drag_left)
        self.bind("<ButtonRelease-1>", self._release_left)
        self.bind("<ButtonPress-2>", self._start_pan)
        self.bind("<B2-Motion>", self.pan_drag)
        self.bind("<ButtonRelease-2>", self._end_pan)
        self.bind("<MouseWheel>", self._zoom)
        self.bind("<Key-f>", lambda event: self.fit())
        self.bind("<Key-n>", lambda event: self.normal_to_selection())

    def _camera_frame(self):
        if not self.camera.moving:
            self._refine_curves()
        self.event_generate("<<CameraChanged>>")

    def display_geometry(self, shape, geometry, mode, selection_mode):
        """Give each curved presentation a tolerance in the units of this view."""
        from build123d import GeomType

        if (any(face.geom_type != GeomType.PLANE for face in geometry.faces())
                or any(edge.geom_type != GeomType.LINE for edge in geometry.edges())):
            refine_curves(shape, self.view.Convert(1))
            self._curves[shape] = geometry
        self.context.Display(shape, mode, selection_mode, False)

    def remove_geometry(self, shape):
        self._curves.pop(shape, None)
        self.context.Remove(shape, False)

    def _refine_curves(self):
        """Refine at the end of a zoom gesture, never on every animation frame."""
        pixel_size = self.view.Convert(1)
        changed = [shape for shape in self._curves if refine_curves(shape, pixel_size)]
        if not changed:
            return
        # Hover highlights also carry their own cached mesh. Detect again at the
        # pointer so a stationary mouse keeps the highlight through a wheel zoom.
        hovering = self.context.HasDetected()
        self.context.ClearDetected(False)
        for shape in changed:
            if shape is self._body:
                redisplay_body(self.context, shape, self._curves[shape])
            else:
                self.context.Redisplay(shape, False, True)
        if hovering:
            x, y = self.winfo_pointerxy()
            self.detect_at(x - self.winfo_rootx(), y - self.winfo_rooty())
        self.view.Redraw()

    @property
    def has_solid(self):
        return self._solid_id is not None

    @property
    def selection(self) -> SelectionState:
        """Read the current transient hover and selection from the viewport."""
        return read_selection(self.context, self._solid_id, self._profile_ids)

    def detect_at(self, x, y, *, redraw=False):
        """Use OCCT's pixel tolerance and owner priorities for hover and click alike."""
        self.context.MoveTo(x, y, self.view, redraw)
        return self.context.DetectedOwner()

    def probe(self, x, y, *, plane=None):
        """Return a world point on a sketch plane or the nearest solid face at a pixel."""
        from build123d import Vector
        from OCP.IntCurvesFace import IntCurvesFace_ShapeIntersector
        from OCP.gp import gp_Dir, gp_Lin, gp_Pnt

        px, py, pz, dx, dy, dz = self.view.ConvertWithProj(round(x), round(y))
        if plane is not None:
            start = Vector(px, py, pz)
            direction = Vector(dx, dy, dz)
            normal = plane.z_dir
            denominator = direction.dot(normal)
            if abs(denominator) < 1e-12:
                return None
            distance = (plane.origin - start).dot(normal) / denominator
            return start + direction * distance

        if self._body is None:
            return None
        if self._intersector is None:
            self._intersector = IntCurvesFace_ShapeIntersector()
            self._intersector.Load(self._body.Shape(), 1e-7)
        # ConvertWithProj starts at the near plane. Restrict the ray to the
        # visible depth interval, including off-axis rays in perspective.
        ray = gp_Lin(gp_Pnt(px, py, pz), gp_Dir(dx, dy, dz))
        camera = self.view.Camera()
        depth = (camera.ZFar() - camera.ZNear()) / ray.Direction().Dot(camera.Direction())
        self._intersector.PerformNearest(ray, 0.0, depth)
        if self._intersector.IsDone() and self._intersector.NbPnt():
            return Vector(self._intersector.Pnt(1))
        return None

    def display(self, result: BuildResult, *, fit: bool = True, visible_profiles=()):
        from OCP.AIS import AIS_Shape
        from OCP.TopAbs import TopAbs_FACE

        if self.menu:
            self.menu.cancel()
        # Re-enter computed mode after Display so OCCT projects the new body
        # using the current hidden-edge style, including Partial's dotted lines.
        computed = self.view.ComputedMode()
        if computed:
            self.view.SetComputedMode(False)
        self.measurements.clear(redraw=False)
        had_selection = self.context.NbSelected() > 0
        self.context.ClearDetected(False)
        self.context.ClearSelected(False)
        self.context.RemoveAll(False)
        self._curves.clear()
        self._profile_ids.clear()
        self.context.Display(self._orientation_cube, False)
        self.context.Display(self._benchy, 0, -1, False)
        # Sketch edits can regenerate repeatedly before the first solid exists.
        fit = fit or (self._solid_id is None and result.solid is not None)
        self._solid_id = result.solid_id
        self._body = None
        self._intersector = None
        if result.solid is not None:
            self._body = body_shape(result.solid)
            mode = 1 if self.view_mode == "shaded" else 0
            self.display_geometry(self._body, result.solid, mode, AIS_Shape.SelectionMode_s(TopAbs_FACE))
            enable_picking(self.context, self._body, result.solid)
        for operation_id in visible_profiles:
            self.show_profile(result.profiles[operation_id], operation_id=operation_id)
        if computed:
            self.view.SetComputedMode(True)
        if fit and (result.solid is not None or visible_profiles):
            self.camera.fit(animate=False)
        else:
            self.view.ZFitAll()
            self.view.Redraw()
        if had_selection:
            self.event_generate("<<SelectionChanged>>")

    def set_view_mode(self, mode):
        """Change the body's presentation while preserving picks and camera pose."""
        if mode not in ("shaded", "wireframe", "partial", "line"):
            raise ValueError(f"Unknown view mode: {mode}")
        if mode == self.view_mode:
            return
        # OCCT reads the context's hidden-line flag when entering computed mode.
        # Leave it first so switching Partial <-> Line also rebuilds the projection.
        if self.view.ComputedMode():
            self.view.SetComputedMode(False)
        drawer = self.context.DefaultDrawer()
        if mode == "partial":
            drawer.EnableDrawHiddenLine()
        else:
            drawer.DisableDrawHiddenLine()
        if self._body is not None:
            self.context.SetDisplayMode(self._body, 1 if mode == "shaded" else 0, False)
        if mode in ("partial", "line"):
            self.view.SetComputedMode(True)
        self.view_mode = mode
        self.view.Redraw()

    def show_profile(self, profile, *, operation_id=None):
        """Pick a free sketch by its outlines, leaving the face inside accessible."""
        from build123d import Compound

        shapes = (*profile.faces, *profile.open_edges)
        if operation_id is not None and shapes:
            shapes = (Compound([edge for shape in shapes for edge in shape.edges()]),)
        for shape in shapes:
            lines = overlay_shape(shape)
            lines.SetColor(occt_color(FREE))
            lines.SetWidth(2.0)
            self.display_geometry(lines, shape, 0, -1 if operation_id is None else 0)
            if operation_id is not None:
                self._profile_ids[lines] = operation_id
                lines.GlobalSelOwner().SetPriority(9)

    def hide_profile(self, operation_id):
        """Suppress the idle outline while the sketch editor owns these edges."""
        for shape, key in self._profile_ids.items():
            if key == operation_id:
                self.context.Erase(shape, False)

    def fit(self):
        self.camera.fit()

    def normal_to_selection(self) -> bool:
        """Align to the one selected flat face, ignoring the current hover."""
        selected = self.selection.selected
        if len(selected) != 1 or selected[0].kind != "face":
            return False
        if not self.camera.normal_to(selected[0].shape):
            return False
        self.context.ClearDetected(True)
        return True

    def _resize(self, event):
        if event.width > 1 and event.height > 1:
            self.view.MustBeResized()
            if not self.camera.moving:
                self._refine_curves()

    def _escape(self, event):
        if self.menu and self.menu.active:
            self.menu.cancel()
        elif self.measurements.active:
            self.measurements.clear()

    def _open_menu(self, event):
        self.open_menu(event.x, event.y)

    def open_menu(self, x, y, *, from_tree=False):
        if self.menu is None or self._left_press is not None or self._pan_start is not None:
            return
        self.camera.stop()
        self.focus_set()
        if from_tree:
            self.context.ClearDetected(True)
        else:
            self.detect_at(x, y, redraw=True)
        self.menu.open(x, y, self.selection)

    def _leave(self, event):
        if self.menu is None or not self.menu.active:
            self.context.ClearDetected(True)

    def _hover(self, event):
        if self.menu and self.menu.active:
            return
        self.detect_at(event.x, event.y, redraw=True)

    def _start_left(self, event):
        if self.menu:
            self.menu.cancel()
        self.focus_set()
        self._pan_start = None
        self._left_press = (event.x, event.y, bool(event.state & CONTROL_MASK))
        self.camera.start_orbit(event.x, event.y)

    def _drag_left(self, event):
        # Keep the press-time gesture even if Shift changes during the drag.
        if self._pan_start is not None:
            self.pan_drag(event)
            return
        if self._left_press is not None:
            x, y, _ = self._left_press
            if max(abs(event.x - x), abs(event.y - y)) < 4:
                return
            self._left_press = None
            self.context.ClearDetected(True)
        self.camera.orbit(event.x, event.y)

    def _release_left(self, event):
        from OCP.AIS import AIS_ViewCubeOwner

        if self._left_press is not None:
            owner = self.detect_at(event.x, event.y)
            if isinstance(owner, AIS_ViewCubeOwner):
                self.context.ClearDetected(False)
                self.camera.snap_to(owner.MainOrientation())
            else:
                self.select_owner(owner, toggle=self._left_press[2])
        self._left_press = None
        self._pan_start = None

    def select_profile(self, operation_id):
        """Link a tree selection to the same native outline used for a direct pick."""
        owner = next((lines.GlobalSelOwner() for lines, key in self._profile_ids.items()
                      if key == operation_id), None)
        self.select_owner(owner)

    def select_owner(self, owner, *, toggle=False):
        """Keep native selection authoritative for both single and additive picks."""
        if toggle and owner is None:
            return
        before = self.selection
        # Profiles are whole operations, outside the additive measurement selection.
        if before.selected_profile or (owner and owner.Selectable() in self._profile_ids):
            toggle = False
        if toggle:
            self.context.AddOrRemoveSelected(owner, False)
        elif owner is None:
            self.context.ClearSelected(False)
        else:
            self.context.SetSelected(owner, False)
        self.view.Redraw()
        after = self.selection
        if (before.selected, before.selected_profile) != (after.selected, after.selected_profile):
            self.event_generate("<<SelectionChanged>>")

    def _start_pan(self, event):
        if self.menu:
            self.menu.cancel()
        self.focus_set()
        self.camera.stop()
        self._left_press = None
        self.context.ClearDetected(True)
        self._pan_start = (event.x, event.y)

    def pan_drag(self, event):
        """Apply a pan only when a pan gesture started, including in drawing mode."""
        if self._pan_start is None:
            return False
        x, y = self._pan_start
        self.camera.pan(event.x - x, event.y - y)
        self._pan_start = (event.x, event.y)
        return True

    def _end_pan(self, event):
        self._pan_start = None

    def _zoom(self, event):
        if self.menu and self.menu.active:
            return
        # Tk on Windows sends 120 units per wheel notch.
        self.camera.zoom_at(event.x, event.y, event.delta / 120)

    def destroy(self):
        if self.menu:
            self.menu.cancel()
        self.camera.stop()
        # Release the OpenGL view while Tk still owns a valid HWND.
        self.event_generate("<<ViewportClosing>>")
        self.measurements.clear(redraw=False)
        self.measurements = self._benchy = None
        self.context.RemoveAll(False)
        self._curves.clear()
        self._intersector = None
        self.view.Remove()
        # Tk widgets can outlive their windows in reference cycles. Drop the
        # native handles now so repeated windows do not retain GPU buffers.
        self._body = self._orientation_cube = self.camera = self.context = self.view = None
        super().destroy()
