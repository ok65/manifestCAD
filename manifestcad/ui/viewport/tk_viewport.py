"""Tk viewport widget, camera gestures and window lifetime."""
import sys
import tkinter as tk

from ...model_3d import BuildResult, CameraController
from ..radial.radial_menu import RadialMenu
from ..selection.picking import enable_picking, read_selection
from ..selection.selection_state import SelectionState
from .appearance import shaded_shape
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
        self.camera = CameraController(self.view, timer=self, on_frame=self._camera_frame)
        self.camera.isometric(animate=False)
        self._orientation_cube = create_orientation_cube()
        self._benchy = create_benchy(self._orientation_cube)
        self.measurements = MeasurementOverlay(self.context, self.view)
        self._solid_id = None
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
        self.event_generate("<<CameraChanged>>")

    @property
    def selection(self) -> SelectionState:
        """Read the current transient hover and selection from the viewport."""
        return read_selection(self.context, self._solid_id)

    def display(self, result: BuildResult, *, fit: bool = True, visible_profiles=()):
        from OCP.AIS import AIS_Shape
        from OCP.TopAbs import TopAbs_FACE

        if self.menu:
            self.menu.cancel()
        self.measurements.clear(redraw=False)
        had_selection = self.context.NbSelected() > 0
        self.context.ClearDetected(False)
        self.context.ClearSelected(False)
        self.context.RemoveAll(False)
        self.context.Display(self._orientation_cube, False)
        self.context.Display(self._benchy, 0, -1, False)
        fit = fit or self._solid_id is None
        self._solid_id = result.solid_id
        if result.solid is not None:
            shape = shaded_shape(result.solid)
            self.context.Display(shape, 1, AIS_Shape.SelectionMode_s(TopAbs_FACE), False)
            enable_picking(self.context, shape, result.solid)
        for operation_id in visible_profiles:
            self.show_profile(result.profiles[operation_id])
        if fit and (result.solid is not None or visible_profiles):
            self.camera.fit(animate=False)
        else:
            self.view.ZFitAll()
            self.view.Redraw()
        if had_selection:
            self.event_generate("<<SelectionChanged>>")

    def show_profile(self, profile, *, editing=False):
        """Show exact sketch wireframes without adding them to solid picking."""
        from OCP.AIS import AIS_Shape
        from OCP.Graphic3d import Graphic3d_ZLayerId_Topmost
        from OCP.Quantity import Quantity_Color, Quantity_TOC_RGB

        for shape in (*profile.faces, *profile.open_edges):
            lines = AIS_Shape(shape.wrapped)
            lines.SetColor(Quantity_Color(0.01, 0.08, 0.52, Quantity_TOC_RGB))
            lines.SetWidth(2.0)
            if editing:
                lines.SetZLayer(Graphic3d_ZLayerId_Topmost)
            self.context.Display(lines, 0, -1, False)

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

    def _escape(self, event):
        if self.menu and self.menu.active:
            self.menu.cancel()
        elif self.measurements.active:
            self.measurements.clear()

    def _open_menu(self, event):
        if self.menu is None or self._left_press is not None or self._pan_start is not None:
            return
        self.camera.stop()
        self.focus_set()
        self._hover(event)
        self.menu.open(event.x, event.y, self.selection)

    def _leave(self, event):
        if self.menu is None or not self.menu.active:
            self.context.ClearDetected(True)

    def _hover(self, event):
        if self.menu and self.menu.active:
            return
        self.context.MoveTo(event.x, event.y, self.view, True)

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
            self.context.MoveTo(event.x, event.y, self.view, False)
            owner = self.context.DetectedOwner()
            if isinstance(owner, AIS_ViewCubeOwner):
                self.context.ClearDetected(False)
                self.camera.snap_to(owner.MainOrientation())
            else:
                self.select_owner(owner, toggle=self._left_press[2])
        self._left_press = None
        self._pan_start = None

    def select_owner(self, owner, *, toggle=False):
        """Keep native selection authoritative for both single and additive picks."""
        if toggle and owner is None:
            return
        before = self.selection.selected
        if toggle:
            self.context.AddOrRemoveSelected(owner, False)
        elif owner is None:
            self.context.ClearSelected(False)
        else:
            self.context.SetSelected(owner, False)
        self.view.Redraw()
        if before != self.selection.selected:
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
        self.measurements.clear(redraw=False)
        self.measurements = self._benchy = None
        self.context.RemoveAll(False)
        self.view.Remove()
        # Tk widgets can outlive their windows in reference cycles. Drop the
        # native handles now so repeated windows do not retain GPU buffers.
        self._orientation_cube = self.camera = self.context = self.view = None
        super().destroy()
