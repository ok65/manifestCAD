"""Interactive fixed-depth extrusion and cut in the model viewport."""
from math import isfinite
import tkinter as tk

from ...parametric_model import FileConflictError
from ..viewport.feature_preview import FeaturePreview
from ..window.transparent_overlay import make_transparent
from ..window.size_bar import SizeBar
from ..theme import CANVAS, INK, MINT
from .depth_handle import project_handle


class FeatureMode(tk.Canvas):
    """Draw the depth handle above the native view and defer saving until Apply."""

    def __init__(self, parent, viewport, session, refresh, tree):
        super().__init__(parent, background=CANVAS, borderwidth=0, highlightthickness=0,
                         takefocus=False)
        make_transparent(self)
        self.frame = viewport
        self.session = session
        self.refresh = refresh
        self.tree = tree
        self.preview = None
        self.handle = self._drag = self._job = None
        self.depth = tk.StringVar(self)
        self.error = tk.StringVar(self)
        self.scale = self.winfo_fpixels("1i") / 96

        self.bar = SizeBar(parent, self.depth, self.apply, self.cancel, flip=self.flip)
        self.bar.bind("<<BarMoved>>", self._draw)
        self.title, self.entry, self.units = self.bar.title, self.bar.entry, self.bar.units
        self.depth.trace_add("write", self._changed)
        self.bind("<ButtonPress-1>", self._press)
        self.bind("<B1-Motion>", self._motion)
        self.bind("<ButtonRelease-1>", self._release)
        self.bind("<Motion>", self._hover)
        self.bind("<ButtonPress-3>", lambda event: "break")
        self.bind("<Configure>", self._draw)
        # Orbit redraws directly. Pans and animated moves report camera frames.
        for sequence in ("<<CameraChanged>>", "<B1-Motion>"):
            viewport.bind(sequence, self._draw, add="+")
        for widget in (self, self.entry):
            widget.bind("<Escape>", self.cancel)
            widget.bind("<Return>", self.apply)

    @property
    def active(self):
        return self.preview is not None

    def start(self, profile_id, mode):
        from build123d import Compound

        profile = self.session.result.profiles[profile_id]
        if profile.open_edges or not profile.faces:
            raise ValueError("Close the sketch outline before creating a feature.")
        bounds = Compound(list(profile.faces)).bounding_box()
        self.centre = bounds.center().project_to_plane(profile.plane)
        self.normal = profile.plane.z_dir
        self.profile_id = profile_id
        self.mode = mode
        self.sign = -1 if mode == "subtract" else 1
        self.title.configure(text="Cut" if mode == "subtract" else "Extrude")
        self.units.configure(text=self.session.model.metadata.get("units", "mm"))
        frame = self.frame
        frame.camera.stop()
        frame.context.ClearDetected(False)
        frame.select_owner(None)
        self.tree.select_operation(profile_id)
        self.preview = FeaturePreview(frame, profile, mode, self.session.result.solid)
        frame.bindtags((str(self), *frame.bindtags()))
        self.place(x=0, y=0, relwidth=1, relheight=1)
        self.tk.call("raise", self._w)
        self.bar.lift()
        self.depth.set("10")
        self.entry.focus_set()
        self.entry.selection_range(0, tk.END)

    def _changed(self, *_):
        if not self.active:
            return
        try:
            value = float(self.depth.get())
        except ValueError:
            value = 0
        if not isfinite(value) or value <= 0:
            self.error.set("Enter a positive depth.")
            self._draw()
            return
        self.error.set("")
        self.signed_depth = self.sign * value
        self._draw()
        # Coalesce pointer events while keeping the handle and text synchronous.
        if self._job is None:
            self._job = self.after(16, self._render)

    def _render(self):
        self._job = None
        if self.error.get():
            return
        try:
            self.preview.update(self.signed_depth)
        except (ValueError, RuntimeError, OverflowError) as exc:
            self.error.set(str(exc))
            self._draw()

    def flip(self):
        self.sign *= -1
        self._changed()

    def _hover(self, event):
        over = self.handle and self.handle.hit(event.x, event.y)
        self.frame.configure(cursor="hand2" if over else "")
        return "break"

    def _press(self, event):
        if event.state & 1:  # Shift-drag pans.
            return
        if self.handle and self.handle.hit(event.x, event.y):
            self.frame.camera.stop()
            self._drag = self.handle, self.signed_depth, event.x, event.y
            self.frame.focus_set()
            return "break"

    def _motion(self, event):
        if self._drag is None:
            return
        handle, initial, x, y = self._drag
        value = round(handle.dragged_depth(initial, event.x - x, event.y - y), 3)
        if value and value != self.signed_depth:
            self.sign = -1 if value < 0 else 1
            self.depth.set(f"{abs(value):.3f}".rstrip("0").rstrip("."))
        return "break"

    def _release(self, event):
        if self._drag is not None:
            self._motion(event)
            self._drag = None
            self._hover(event)
            return "break"

    def _draw(self, event=None):
        if not self.active:
            return
        self.delete("all")
        s = self.scale
        self.handle = project_handle(self.frame.view, self.centre, self.normal, self.signed_depth, s)
        x, y = self.handle.start
        tx, ty = self.handle.tip
        for colour, width, head in ((INK, 8, (21, 24, 11)), (MINT, 4, (17, 20, 8))):
            self.create_line(x, y, tx, ty, fill=colour, width=width*s, arrow="last",
                             arrowshape=tuple(round(v*s) for v in head), capstyle="round")
        self.create_oval(x-5*s, y-5*s, x+5*s, y+5*s, fill=MINT, outline=INK, width=2*s)
        self._place_bar()

    def _beside_handle(self, width, height, w, h):
        x, y = self.handle.start
        tx, ty = self.handle.tip
        gap = round(22 * self.scale)
        # Prefer the side away from the shaft. Try above and below near the edges.
        sides = [(tx + gap, ty - h / 2), (tx - gap - w, ty - h / 2)]
        if tx < x:
            sides.reverse()
        vertical = [(tx - w / 2, ty + gap), (tx - w / 2, ty - gap - h)]
        if ty < y:
            vertical.reverse()
        for left, top in (sides[0], *vertical, sides[1]):
            if 4 <= left <= width - w - 4 and 4 <= top <= height - h - 4:
                break
        return left, top

    def _place_bar(self):
        width, height = self.frame.winfo_width(), self.frame.winfo_height()
        w, h = self.bar.winfo_reqwidth(), self.bar.winfo_reqheight()
        left, top = self.bar.show(width, height, *self._beside_handle(width, height, w, h))
        if self.error.get():
            text = self.create_text(left+8, 0, text=self.error.get(), width=w-16, anchor="nw",
                                    fill="white", font=("Segoe UI", 9))
            _, y1, _, y2 = self.bbox(text)
            box_height = y2 - y1 + 16
            ey = top + h + 6
            if ey + box_height > height:
                ey = max(4, top - box_height - 6)
            self.move(text, 0, ey + 8)
            box = self.create_rectangle(left, ey, left+w, ey+box_height, fill="#822e27", outline="")
            self.tag_lower(box, text)

    def apply(self, event=None):
        if self.error.get():
            return "break"
        try:
            direction = "reverse" if self.sign < 0 else "forward"
            feature_id = self.session.create_feature(self.profile_id, self.mode,
                                                     abs(self.signed_depth), direction)
        except (OSError, ValueError, RuntimeError, OverflowError, FileConflictError) as exc:
            self.error.set(str(exc))
            self._draw()
            return "break"
        self.cancel()
        self.refresh()
        self.tree.select_operation(feature_id, collapse=True)
        return "break"

    def cancel(self, event=None):
        if not self.active:
            return
        if self._job is not None:
            self.after_cancel(self._job)
            self._job = None
        self.preview.clear()
        self.preview = self.handle = self._drag = None
        self.frame.bindtags(tuple(tag for tag in self.frame.bindtags() if tag != str(self)))
        self.frame.configure(cursor="")
        self.bar.hide()
        self.place_forget()
        self.delete("all")
        self.frame.focus_set()
        return "break"
