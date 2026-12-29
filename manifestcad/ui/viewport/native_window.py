"""Connect an OCCT view to a Windows child window owned by Tk."""
import tkinter as tk

from ..theme import CANVAS
from .appearance import highlight_styles, occt_color


def _native_window(frame: tk.Frame):
    import ctypes
    from OCP.WNT import WNT_Window

    # OCP exposes the existing-HWND overload as a non-owning PyCapsule.
    # Tk owns the child window. Never truncate the handle to a 32-bit integer.
    capsule = ctypes.pythonapi.PyCapsule_New
    capsule.argtypes = (ctypes.c_void_p, ctypes.c_char_p, ctypes.c_void_p)
    capsule.restype = ctypes.py_object
    return WNT_Window(capsule(frame.winfo_id(), None, None))


def create_view(frame: tk.Frame):
    """Return the interactive context and view for the frame's native window."""
    from OCP.AIS import AIS_InteractiveContext
    from OCP.Aspect import Aspect_DisplayConnection
    from OCP.Graphic3d import Graphic3d_TypeOfLimit_MaxMsaa
    from OCP.OpenGl import OpenGl_GraphicDriver
    from OCP.V3d import V3d_AmbientLight, V3d_DirectionalLight, V3d_Viewer
    from OCP.gp import gp_Dir

    driver = OpenGl_GraphicDriver(Aspect_DisplayConnection())
    viewer = V3d_Viewer(driver)
    # Offset the light from the eye so adjacent faces read differently during orbit.
    viewer.SetLightOn(V3d_AmbientLight())
    viewer.SetLightOn(V3d_DirectionalLight(gp_Dir(0.4, -0.6, -1), theIsHeadlight=True))
    context = AIS_InteractiveContext(viewer)
    highlight_styles(context)
    context.SetPixelTolerance(5)
    view = viewer.CreateView()
    view.SetWindow(_native_window(frame))
    # The driver knows the hardware limit once the window has a GL context.
    limit = driver.InquireLimit(Graphic3d_TypeOfLimit_MaxMsaa)
    view.ChangeRenderingParams().NbMsaaSamples = next((n for n in (8, 4, 2) if n <= limit), 0)
    view.SetBackgroundColor(occt_color(CANVAS))
    return context, view
