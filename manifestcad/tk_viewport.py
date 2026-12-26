"""Windows Tk host for the native OpenCascade viewport."""
import sys
import tkinter as tk

from .geometry import BuildResult


def _native_window(frame: tk.Frame):
    import ctypes
    from OCP.WNT import WNT_Window

    # OCP exposes the existing-HWND overload as a non-owning PyCapsule.
    # Tk owns the child window. Never truncate the handle to a 32-bit integer.
    capsule = ctypes.pythonapi.PyCapsule_New
    capsule.argtypes = (ctypes.c_void_p, ctypes.c_char_p, ctypes.c_void_p)
    capsule.restype = ctypes.py_object
    return WNT_Window(capsule(frame.winfo_id(), None, None))


class TkViewport(tk.Frame):
    """Display a generated body independently of its source document."""

    def __init__(self, parent):
        if sys.platform != "win32":
            raise RuntimeError("The first Tk viewport requires Windows")
        from OCP.AIS import AIS_InteractiveContext
        from OCP.Aspect import Aspect_DisplayConnection
        from OCP.OpenGl import OpenGl_GraphicDriver
        from OCP.Quantity import Quantity_TOC_RGB
        from OCP.V3d import V3d_AmbientLight, V3d_DirectionalLight, V3d_Viewer, V3d_XposYnegZpos
        from OCP.gp import gp_Dir

        super().__init__(parent, background="#eeecea", borderwidth=0, highlightthickness=0)
        viewer = V3d_Viewer(OpenGl_GraphicDriver(Aspect_DisplayConnection()))
        # Offset the light from the eye so adjacent faces read differently during orbit.
        viewer.SetLightOn(V3d_AmbientLight())
        viewer.SetLightOn(V3d_DirectionalLight(gp_Dir(0.4, -0.6, -1), theIsHeadlight=True))
        self.context = AIS_InteractiveContext(viewer)
        self.view = viewer.CreateView()
        self.view.SetWindow(_native_window(self))
        self.view.ChangeRenderingParams().NbMsaaSamples = 4
        self.view.SetBackgroundColor(Quantity_TOC_RGB, 0.86, 0.84, 0.82)
        self.view.SetProj(V3d_XposYnegZpos)
        self._pan_start = None
        self.bind("<Configure>", self._resize)
        self.bind("<Expose>", lambda event: self.view.Redraw())
        self.bind("<ButtonPress-1>", self._start_orbit)
        self.bind("<Shift-ButtonPress-1>", self._start_pan)
        self.bind("<B1-Motion>", self._drag_left)
        self.bind("<ButtonRelease-1>", self._end_pan)
        self.bind("<ButtonPress-2>", self._start_pan)
        self.bind("<B2-Motion>", self._pan)
        self.bind("<ButtonRelease-2>", self._end_pan)
        self.bind("<MouseWheel>", self._zoom)
        self.bind("<Key-f>", lambda event: self.fit())

    def display(self, result: BuildResult):
        from OCP.AIS import AIS_Shape
        from OCP.Aspect import Aspect_TOL_SOLID
        from OCP.GeomAbs import GeomAbs_C0
        from OCP.Prs3d import Prs3d_LineAspect
        from OCP.Quantity import Quantity_Color, Quantity_TOC_RGB

        self.context.RemoveAll(False)
        if result.solid is not None:
            shape = AIS_Shape(result.solid.wrapped)
            shape.SetColor(Quantity_Color(0.55, 0.61, 0.67, Quantity_TOC_RGB))
            edge_color = Quantity_Color(0.045, 0.06, 0.07, Quantity_TOC_RGB)
            shape.Attributes().SetFaceBoundaryAspect(Prs3d_LineAspect(edge_color, Aspect_TOL_SOLID, 1))
            shape.Attributes().SetFaceBoundaryDraw(True)
            # Outline sharp joins and leave smooth boundaries such as cylinder seams unmarked.
            shape.Attributes().SetFaceBoundaryUpperContinuity(GeomAbs_C0)
            self.context.Display(shape, 1, 0, False)
        self.fit()

    def fit(self):
        self.view.FitAll(0.15, False)
        self.view.Redraw()

    def _resize(self, event):
        if event.width > 1 and event.height > 1:
            self.view.MustBeResized()

    def _start_orbit(self, event):
        self.focus_set()
        self._pan_start = None
        self.view.StartRotation(event.x, event.y)

    def _drag_left(self, event):
        # Keep the press-time gesture even if Shift changes during the drag.
        if self._pan_start is None:
            self.view.Rotation(event.x, event.y)
        else:
            self._pan(event)

    def _start_pan(self, event):
        self.focus_set()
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
