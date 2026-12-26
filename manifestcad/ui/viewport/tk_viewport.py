"""Tk viewport widget, camera gestures and window lifetime."""
import sys
import tkinter as tk

from ...model_3d import BuildResult
from ..selection.picking import enable_picking
from .appearance import shaded_shape
from .native_window import create_view


class TkViewport(tk.Frame):
    """Display a generated body independently of its source document."""

    def __init__(self, parent):
        if sys.platform != "win32":
            raise RuntimeError("The first Tk viewport requires Windows")

        super().__init__(parent, background="#eeecea", borderwidth=0, highlightthickness=0)
        self.context, self.view = create_view(self)
        self._pan_start = None
        self._left_press = None
        self.bind("<Configure>", self._resize)
        self.bind("<Expose>", lambda event: self.view.Redraw())
        self.bind("<Motion>", self._hover)
        self.bind("<Leave>", lambda event: self.context.ClearDetected(True))
        self.bind("<ButtonPress-1>", self._start_left)
        self.bind("<Shift-ButtonPress-1>", self._start_pan)
        self.bind("<B1-Motion>", self._drag_left)
        self.bind("<ButtonRelease-1>", self._release_left)
        self.bind("<ButtonPress-2>", self._start_pan)
        self.bind("<B2-Motion>", self._pan)
        self.bind("<ButtonRelease-2>", self._end_pan)
        self.bind("<MouseWheel>", self._zoom)
        self.bind("<Key-f>", lambda event: self.fit())

    def display(self, result: BuildResult):
        from OCP.AIS import AIS_Shape
        from OCP.TopAbs import TopAbs_FACE

        self.context.ClearDetected(False)
        self.context.ClearSelected(False)
        self.context.RemoveAll(False)
        if result.solid is not None:
            shape = shaded_shape(result.solid)
            self.context.Display(shape, 1, AIS_Shape.SelectionMode_s(TopAbs_FACE), False)
            enable_picking(self.context, shape, result.solid)
        self.fit()

    def fit(self):
        self.view.FitAll(0.15, False)
        self.view.Redraw()

    def _resize(self, event):
        if event.width > 1 and event.height > 1:
            self.view.MustBeResized()

    def _hover(self, event):
        self.context.MoveTo(event.x, event.y, self.view, True)

    def _start_left(self, event):
        self.focus_set()
        self._pan_start = None
        self._left_press = (event.x, event.y)
        self.view.StartRotation(event.x, event.y)

    def _drag_left(self, event):
        # Keep the press-time gesture even if Shift changes during the drag.
        if self._pan_start is not None:
            self._pan(event)
            return
        if self._left_press is not None:
            x, y = self._left_press
            if max(abs(event.x - x), abs(event.y - y)) < 4:
                return
            self._left_press = None
            self.context.ClearDetected(True)
        self.view.Rotation(event.x, event.y)

    def _release_left(self, event):
        if self._left_press is not None:
            self.context.MoveTo(event.x, event.y, self.view, False)
            self.context.SelectDetected()
            self.view.Redraw()
        self._left_press = None
        self._pan_start = None

    def _start_pan(self, event):
        self.focus_set()
        self._left_press = None
        self.context.ClearDetected(True)
        self._pan_start = (event.x, event.y)

    def _pan(self, event):
        if self._pan_start is None:
            return
        x, y = self._pan_start
        self.view.Pan(event.x - x, y - event.y)
        self._pan_start = (event.x, event.y)

    def _end_pan(self, event):
        self._pan_start = None

    def _zoom(self, event):
        # Windows sends 120 units per wheel notch. OCCT expects a pixel drag.
        travel = round(event.delta * 15 / 120)
        if travel:
            self.view.StartZoomAtPoint(event.x, event.y)
            self.view.ZoomAtPoint(0, 0, travel, 0)

    def destroy(self):
        # Release the OpenGL view while Tk still owns a valid HWND.
        self.view.Remove()
        super().destroy()
