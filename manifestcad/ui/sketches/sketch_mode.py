"""A face-on drawing surface for one existing sketch operation at a time."""
import math
import tkinter as tk
from tkinter import messagebox

from ...model_3d.sketches.drawing import make_entity, sketch_nodes
from ...model_3d.sketches.placement import coincident_plane
from ..window.transparent_overlay import make_transparent
from .preview import draw_badge, draw_preview
from .shape_command import ShapeCommand


class SketchMode(tk.Canvas):
    """Keep pointer gestures and temporary profile graphics out of the model."""

    def __init__(self, parent, viewport, session, refresh, tree, settings):
        super().__init__(parent, background="#eeecea", borderwidth=0, highlightthickness=0,
                         takefocus=False)
        make_transparent(self)
        self.frame = viewport
        self.session = session
        self.settings = settings
        self.modes = {"circle": "centred", "square": "centred"}
        self._nodes = []
        self._pending = []
        self._screen_nodes = {}
        self.tree = tree
        self.refresh = refresh
        self.operation_id = None
        self.tool = None
        self.anchor = None
        self._press = None
        self.bind("<Escape>", self._escape)
        self.bind("<Motion>", self._motion)
        self.bind("<ButtonPress-3>", self._menu)
        self.bind("<ButtonPress-1>", self._press_left)
        self.bind("<ButtonRelease-1>", self._release_left)
        self.bind("<Leave>", self._leave)
        self.bind("<B1-Motion>", self._drag)
        self.bind("<Configure>", self._redraw)
        self.bind("<Key-n>", lambda event: "break")
        # Drawing coordinates require the final face-on camera. During a turn,
        # ignore plane input while still allowing Escape and window events.
        for gesture in ("<MouseWheel>", "<ButtonPress-2>", "<Shift-ButtonPress-1>", "<Key-f>"):
            self.bind(gesture, self._wait_for_plane)
        for gesture in ("<B2-Motion>", "<<CameraChanged>>"):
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
        self._needs_loop = operation_id in self.session.extruded_profiles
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
        geometry = self.session.model.get_operation(self.operation_id)["parameters"]["geometry"]
        self._nodes = sketch_nodes(geometry)
        self.frame.show_profile(profile, editing=True)
        self.frame.view.Redraw()

    def commands(self):
        return {
            "Shapes": {
                "Line": lambda: self._set_tool("line"),
                "Circle": ShapeCommand(self._set_tool, "circle"),
                "Square": ShapeCommand(self._set_tool, "square"),
            },
            "Sketch": {"Finish": self.finish},
        }

    def _local(self, x, y):
        # With orbit disabled the orthographic ray runs along the plane normal.
        # The view's projection plane can be far from the actual sketch.
        point = self.frame.view.ConvertWithProj(x, y)[:3]
        local = self.plane.to_local_coords(point)
        return local.X, local.Y

    def _screen(self, point):
        return self.frame.view.Convert(*self.plane.from_local_coords((*point, 0)))

    def _snap(self, x, y):
        """Compare in screen pixels and use the original model coordinates on a hit."""
        limit = self.settings["snap_distance_px"]
        if limit <= 0:
            return None
        best = None
        for node, (sx, sy) in self._screen_nodes.items():
            if node == self.anchor:
                continue
            distance = math.hypot(sx - x, sy - y)
            if distance <= limit:
                best, limit = node, distance
        return best

    def _point(self, x, y):
        node = self._snap(x, y)
        return node if node is not None else self._local(x, y)

    def _entity(self, end):
        return make_entity(self.tool, self.modes.get(self.tool), self.anchor, end)

    def _wait_for_plane(self, event):
        if self.frame.camera.moving and not self.frame.camera.zooming:
            return "break"

    def _menu(self, event):
        if self._wait_for_plane(event):
            return "break"
        self.frame.camera.stop()
        # Drawing commands use the plane, so avoid highlighting the solid beneath it.
        self.frame.focus_set()
        self.frame.menu.open(event.x, event.y, self.frame.selection)
        return "break"

    def _set_tool(self, tool, mode=None):
        if mode is not None:
            self.modes[tool] = mode
        self._pending.clear()
        self.tool = tool
        self._press = self.anchor = None
        self._redraw()

    def _preview_at_pointer(self):
        frame = self.frame
        self._preview(frame.winfo_pointerx() - frame.winfo_rootx(),
                      frame.winfo_pointery() - frame.winfo_rooty())

    def _drag(self, event):
        # Keep orbit locked, even if the user changes Shift during a drag.
        if self.frame.pan_drag(event):
            self._redraw()
        elif self._press is not None:
            self._preview(event.x, event.y)
        return "break"

    def _motion(self, event):
        if event.state & 0x0700:
            return
        if self.tool:
            self._preview(event.x, event.y)
        return "break"

    def _leave(self, event):
        self.delete("tool")
        self.delete("snap")

    def _preview(self, x, y):
        self.delete("tool")
        self.delete("preview")
        self.delete("snap")
        draw_badge(self, self.tool, x, y)
        node = self._snap(x, y)
        if node is not None:
            x, y = self._screen_nodes[node]
            self.create_rectangle(x-6, y-6, x+6, y+6, outline="white", width=4, tags="snap")
            self.create_rectangle(x-6, y-6, x+6, y+6, outline="#e05806", width=2, tags="snap")
        if self.anchor is None:
            return

        end = node if node is not None else self._local(x, y)
        entity = self._entity(end)
        size = draw_preview(self, self.tool, self.modes.get(self.tool), self._screen,
                            self.anchor, end, entity)
        self._hint(f"{size} {self.units}    ·    Click to place")

    def _press_left(self, event):
        if self._wait_for_plane(event):
            return "break"
        self.frame.camera.stop()
        if event.state & 1:
            return  # Shift + left drag pans.
        self.frame.focus_set()
        self.frame.menu.cancel()
        if self.tool:
            starting = self.anchor is None
            if starting:
                self.anchor = self._point(event.x, event.y)
            self._press = event.x, event.y, starting
            self._preview(event.x, event.y)
        return "break"

    def _release_left(self, event):
        if self._press is None:
            return  # A pan still needs the viewport's release handler.
        x, y, starting = self._press
        self._press = None
        # Allow a little jitter on the first click. A deliberate drag places immediately.
        if starting and max(abs(event.x - x), abs(event.y - y)) < self.settings["drag_threshold_px"]:
            return "break"
        end = self._point(event.x, event.y)
        if math.dist(self.anchor, end) <= 1e-6:
            return "break"
        entity = self._entity(end)
        # An extrusion needs a complete profile at each regeneration. Stage its
        # segments locally and submit the closed loop as one document change.
        if self.tool == "line" and self._needs_loop:
            if not self._pending or end != tuple(self._pending[0]["start"]):
                self._pending.append(entity)
                self.anchor = end
                self._redraw()
                return "break"
            if len(self._pending) < 2:
                return "break"
        try:
            self.session.add_entities(self.operation_id, [*self._pending, entity])
        except (OSError, RuntimeError, ValueError) as exc:
            messagebox.showerror(f"Cannot place {self.tool}", str(exc), parent=self.master)
            return "break"
        self._pending.clear()
        self.anchor = end if self.tool == "line" else None
        self.refresh()
        self._show_profile()
        self._redraw()
        return "break"

    def _escape(self, event):
        if self.frame.menu.active:
            return  # The wheel consumes this Escape.
        if self.tool:
            self._set_tool(None)
        else:
            self.finish()
        return "break"

    def _redraw(self, event=None):
        if not self.active:
            return
        self.delete("all")
        self._screen_nodes.clear()
        self.create_text(self.winfo_width()/2, 30, tags="hint",
                         font=("Segoe UI", 10, "bold"), fill="white")
        if self.tool:
            for segment in self._pending:
                self.create_line(*self._screen(segment["start"]), *self._screen(segment["end"]),
                                 fill="#007466", width=2, tags="pending")
            points = self._nodes + sketch_nodes(self._pending)
            self._screen_nodes = {point: self._screen(point) for point in points}
            if self.settings["snap_distance_px"] > 0:
                for x, y in self._screen_nodes.values():
                    self.create_oval(x-3, y-3, x+3, y+3, fill="white", outline="#00675f", tags="node")
            first = "start" if self.tool == "line" else (
                "corner" if self.modes[self.tool] == "corner" else "centre")
            self._hint(f"Click {first} or drag")
            self._preview_at_pointer()
        else:
            self._hint("Right-drag for shapes")

    def _hint(self, prompt):
        if self.tool:
            label = self.tool.title()
            if self.tool in self.modes:
                mode = "Centred" if self.modes[self.tool] == "centred" else "Corner to corner"
                label = f"{label} · {mode}"
            instruction = "Close loop to save · Esc discards draft" if self._pending else "Esc clears tool"
            text = f"{self.name}    ·    {label}    ·    {prompt}    ·    {instruction}"
        else:
            text = f"{self.name}    ·    {prompt}    ·    Esc to finish"
        self.itemconfigure("hint", text=text)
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
        self.operation_id = self.tool = self.anchor = self._press = None
        self._nodes = []
        self._pending.clear()
        self._screen_nodes.clear()
        self.refresh()
        frame.camera.restore(self._camera)
        self._camera = None
