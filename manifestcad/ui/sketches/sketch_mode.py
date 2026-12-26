"""A face-on drawing surface for one existing sketch operation at a time."""
import math
import tkinter as tk
from tkinter import messagebox

from ...model_3d.sketches.placement import coincident_plane
from ..window.transparent_overlay import make_transparent


class SketchMode(tk.Canvas):
    """Keep pointer gestures and temporary profile graphics out of the model."""

    def __init__(self, parent, viewport, session, refresh, tree):
        super().__init__(parent, background="#eeecea", borderwidth=0, highlightthickness=0,
                         takefocus=False)
        make_transparent(self)
        self.frame = viewport
        self.session = session
        self.tree = tree
        self.refresh = refresh
        self.operation_id = None
        self.centre = None
        self.bind("<Escape>", self._escape)
        self.bind("<Motion>", self._motion)
        self.bind("<ButtonPress-3>", self._menu)
        self.bind("<ButtonPress-1>", self._click)
        self.bind("<B1-Motion>", self._drag)
        self.bind("<Configure>", self._redraw)
        self.bind("<Key-n>", lambda event: "break")
        for gesture in ("<B2-Motion>", "<MouseWheel>", "<Key-f>"):
            viewport.bind(gesture, self._redraw, add="+")

    @property
    def active(self):
        return self.operation_id is not None

    def create_sketch(self, pick):
        try:
            ref = coincident_plane(pick.solid_id, pick.shape)
            op_id = self.session.create_sketch(ref)
        except (OSError, RuntimeError, ValueError) as exc:
            messagebox.showerror("Cannot create sketch", str(exc), parent=self.master)
            return
        self.refresh()
        self.enter(op_id, pick.shape)

    def enter(self, operation_id, face=None):
        from OCP.Graphic3d import Graphic3d_Camera

        frame = self.frame
        self.operation_id = operation_id
        self.tree.select_operation(operation_id)
        self.plane = self.session.result.profiles[operation_id].plane
        self._camera = Graphic3d_Camera(frame.view.Camera())
        frame.menu.cancel()
        frame.context.ClearDetected(False)
        frame.select_owner(None)
        # The tree gets first refusal. Intercept drawing gestures before orbit and picking.
        tags = list(frame.bindtags())
        tags.insert(tags.index(str(frame)), str(self))
        frame.bindtags(tags)
        self.place(x=0, y=0, relwidth=1, relheight=1)
        frame.focus_set()
        frame.configure(cursor="crosshair")
        self.name = self.session.model.get_operation(self.operation_id)["name"]
        self.units = self.session.model.metadata.get("units", "mm")
        self._show_profile()
        frame.camera.frame_sketch(self.plane, face)
        self._redraw()

    def _show_profile(self):
        profile = self.session.result.profiles[self.operation_id]
        self.frame.show_profile(profile, editing=True)
        self.frame.view.Redraw()

    def commands(self):
        return {"Shapes": {"Circle": self._start_circle}, "Sketch": {"Finish": self.finish}}

    def _local(self, x, y):
        # With orbit disabled the orthographic ray runs along the plane normal.
        # The view's projection plane can be far from the actual sketch.
        point = self.frame.view.ConvertWithProj(x, y)[:3]
        local = self.plane.to_local_coords(point)
        return local.X, local.Y

    def _menu(self, event):
        # Drawing commands use the plane, so avoid highlighting the solid beneath it.
        self.frame.focus_set()
        self.frame.menu.open(event.x, event.y, self.frame.selection)
        return "break"

    def _start_circle(self):
        x, y = self.frame.menu.press_point
        self.centre = self._local(x, y)
        self._preview_at_pointer()

    def _preview_at_pointer(self):
        frame = self.frame
        self._preview(frame.winfo_pointerx() - frame.winfo_rootx(),
                      frame.winfo_pointery() - frame.winfo_rooty())

    def _drag(self, event):
        # Keep orbit locked, even if the user changes Shift during a drag.
        if self.frame.pan_drag(event):
            self._redraw()
        return "break"

    def _motion(self, event):
        if event.state & 0x0700:
            return
        if self.centre is not None:
            self._preview(event.x, event.y)
        return "break"

    def _preview(self, x, y):
        self.delete("preview")
        cx, cy = self.frame.view.Convert(*self.plane.from_local_coords((*self.centre, 0)))
        r = math.hypot(x - cx, y - cy)
        self.create_oval(cx-r, cy-r, cx+r, cy+r, outline="#007466", width=2, tags="preview")
        self.create_line(cx, cy, x, y, fill="#164958", dash=(4, 3), tags="preview")
        self.create_oval(cx-3, cy-3, cx+3, cy+3, fill="#007466", outline="white", tags="preview")
        radius = math.dist(self.centre, self._local(x, y))
        text = (f"{self.name}    ·    R {radius:.2f} {self.units}"
                "    ·    Click to place    ·    Esc cancels")
        self.itemconfigure("hint", text=text)
        self._backdrop()

    def _click(self, event):
        if event.state & 1:
            return  # Shift + left drag pans.
        self.frame.focus_set()
        self.frame.menu.cancel()
        if self.centre is not None:
            radius = math.dist(self.centre, self._local(event.x, event.y))
            if radius <= 1e-6:
                return "break"
            try:
                self.session.add_circle(self.operation_id, self.centre, radius)
            except (OSError, RuntimeError, ValueError) as exc:
                messagebox.showerror("Cannot place circle", str(exc), parent=self.master)
                return "break"
            self.centre = None
            self.refresh()
            self._show_profile()
            self._redraw()
        return "break"

    def _escape(self, event):
        if self.frame.menu.active:
            return  # The wheel consumes this Escape.
        if self.centre is not None:
            self.centre = None
            self._redraw()
        else:
            self.finish()
        return "break"

    def _redraw(self, event=None):
        if not self.active:
            return
        self.delete("all")
        text = f"{self.name}    ·    Right-drag for shapes    ·    Esc to finish"
        self.create_text(self.frame.winfo_width()/2, 30, text=text, tags="hint",
                         font=("Segoe UI", 10, "bold"), fill="white")
        if self.centre is not None:
            self._preview_at_pointer()
        else:
            self._backdrop()

    def _backdrop(self):
        self.delete("panel")
        x1, y1, x2, y2 = self.bbox("hint")
        self.create_rectangle(x1-12, y1-6, x2+12, y2+6, fill="#142f40", outline="", tags="panel")
        self.tag_raise("hint")

    def finish(self):
        if not self.active:
            return
        frame = self.frame
        frame.menu.cancel()
        frame.bindtags(tuple(tag for tag in frame.bindtags() if tag != str(self)))
        frame.configure(cursor="")
        self.place_forget()
        self.delete("all")
        self.operation_id = self.centre = None
        self.refresh()
        frame.view.SetCamera(self._camera)
        self._camera = None
        frame.view.ZFitAll()
        frame.view.Redraw()
