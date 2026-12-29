"""Charcoal surfaces and interaction colours shared by the desktop UI."""
import sys
from tkinter import ttk


CANVAS = "#252525"
PANEL = "#1c1c1c"
CONTROL = "#343434"
BORDER = "#646464"
TEXT = "#eeeeee"
MUTED = "#b2b2b2"
MINT = "#79efb5"
SELECTED = "#244537"
FREE = "#66aeff"
MODEL = "#52c8b9"
ACTIVE = "#ffac58"
ERROR = "#ff8b81"
INK = "#141414"


def dark_title_bar(window):
    """Ask the Windows compositor for dark caption buttons on supported systems."""
    if sys.platform != "win32":
        return
    import ctypes
    from ctypes import wintypes

    parent = ctypes.windll.user32.GetParent
    parent.argtypes = [wintypes.HWND]
    parent.restype = wintypes.HWND
    set_attribute = ctypes.windll.dwmapi.DwmSetWindowAttribute
    set_attribute.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]

    # Tk's native wrapper owns the title bar. Older Windows versions ignore
    # unsupported attributes and retain the system caption.
    def caption(event):
        if event.widget is not window:
            return
        hwnd = parent(window.winfo_id())
        # DWMWA_USE_IMMERSIVE_DARK_MODE, DWMWA_CAPTION_COLOR, DWMWA_TEXT_COLOR.
        # The caption and text are monochrome, so COLORREF byte order is immaterial.
        for attribute, value in ((20, 1), (35, int(PANEL[1:], 16)), (36, int(TEXT[1:], 16))):
            data = wintypes.DWORD(value)
            set_attribute(hwnd, attribute, ctypes.byref(data), ctypes.sizeof(data))

    # Tk may recreate the native top-level while setting up its window styles.
    window.bind("<Map>", caption, add="+")


def configure(root):
    """Use colourable ttk widgets for the start panel and operation editor."""
    root.configure(background=CANVAS)
    dark_title_bar(root)
    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure(".", background=PANEL, foreground=TEXT, fieldbackground=CONTROL,
                    bordercolor=BORDER, lightcolor=CONTROL, darkcolor=PANEL,
                    troughcolor=PANEL, arrowcolor=TEXT, focuscolor=MINT,
                    selectbackground=SELECTED, selectforeground=TEXT, insertcolor=TEXT)
    style.configure("TButton", background=CONTROL, padding=(9, 5))
    style.map("TButton", background=[("pressed", SELECTED), ("active", SELECTED)],
              foreground=[("disabled", MUTED), ("active", MINT)],
              bordercolor=[("focus", MINT), ("active", MINT)])
    style.map("TEntry", bordercolor=[("focus", MINT)])
    style.configure("TCheckbutton", indicatorbackground=CONTROL, indicatorforeground=MINT)
    style.map("TCheckbutton", background=[("active", PANEL)],
              indicatorbackground=[("selected", SELECTED), ("active", CONTROL)])
    style.configure("TScrollbar", background=CONTROL)
    style.map("TScrollbar", background=[("active", BORDER)])
    root.option_add("*Menu.background", PANEL)
    root.option_add("*Menu.foreground", TEXT)
    root.option_add("*Menu.activeBackground", SELECTED)
    root.option_add("*Menu.activeForeground", MINT)
