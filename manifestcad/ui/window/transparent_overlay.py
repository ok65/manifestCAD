"""Windows compositing for Tk overlays above the native OpenGL surface."""


def make_transparent(widget):
    """Key out the canvas background and route pointer input through its sibling."""
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    get_style = user32.GetWindowLongW
    get_style.argtypes = (wintypes.HWND, ctypes.c_int)
    get_style.restype = wintypes.LONG
    set_style = user32.SetWindowLongW
    set_style.argtypes = (wintypes.HWND, ctypes.c_int, wintypes.LONG)
    set_style.restype = wintypes.LONG
    set_key = user32.SetLayeredWindowAttributes
    set_key.argtypes = (wintypes.HWND, wintypes.DWORD, wintypes.BYTE, wintypes.DWORD)
    set_key.restype = wintypes.BOOL

    # Use the canvas's own HWND. Applying the key to the root would punch
    # through the entire application to the desktop instead of revealing the part.
    hwnd = widget.winfo_id()
    GWL_EXSTYLE = -20
    WS_EX_LAYERED = 0x80000
    WS_EX_TRANSPARENT = 0x20
    LWA_COLORKEY = 1
    style = get_style(hwnd, GWL_EXSTYLE)
    ctypes.set_last_error(0)
    previous = set_style(hwnd, GWL_EXSTYLE, style | WS_EX_LAYERED | WS_EX_TRANSPARENT)
    if not previous and ctypes.get_last_error():
        raise ctypes.WinError(ctypes.get_last_error())

    red, green, blue = widget.winfo_rgb(widget.cget("background"))
    key = (red >> 8) | ((green >> 8) << 8) | ((blue >> 8) << 16)
    if not set_key(hwnd, key, 255, LWA_COLORKEY):
        raise ctypes.WinError(ctypes.get_last_error())
