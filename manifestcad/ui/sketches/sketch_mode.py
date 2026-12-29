"""Sketch editing on a face-aligned plane in the native viewport."""
import math
import tkinter as tk
from tkinter import messagebox

from ...model_3d.sketches.constraints import (
    DIMENSIONS, bind_constraints, choices, measure, points, stored_constraints,
)
from ...model_3d.sketches.drawing import centre_arc, make_entity, shape_lines
from ...model_3d.sketches.fillet import corner, fillet
from ...model_3d.sketches.placement import coincident_plane
from ...model_3d.sketches.snapping import Snap, SnapIndex, placement_links
from ...model_3d.sketches.solver import mobility, solve
from .. import theme
from ..window.size_bar import SizeBar
from . import constraint_overlay as overlay
from .clipboard import SketchClipboard
from .preview import draw_badge, draw_preview, draw_snap
from .scene import SketchScene
from .shape_command import ShapeCommand
from .world import SketchLines


class SketchMode(SketchScene):
    """Keep pointer gestures and temporary profile graphics out of the model."""

    def __init__(self, parent, viewport, session, refresh, tree, settings):
        super().__init__(parent, viewport)
        self.session = session
        self.settings = settings
        self.modes = {"circle": "centred", "square": "centred", "rectangle": "corner"}
        self._arc_start = self._start_hit = self._fillet_pair = None
        self.sides = 6
        self._clipboard = SketchClipboard()
        self._paste_count = 0
        self._pending = []
        self._pending_links = []
        self._anchor_hit = self._snap_index = None
        self.tree = tree
        self.refresh = refresh
        self.operation_id = None
        self.tool = None
        self.anchor = None
        self._press = None
        self._dimension_index = self._dimension_job = None
        self._size = tk.StringVar(self)
        self._size_bar = SizeBar(parent, self._size, self._apply_size, self._cancel_size)
        self._size_bar.entry.bind("<Return>", self._apply_size)
        self._size_bar.entry.bind("<Escape>", self._cancel_size)
        self._size_bar.bind("<<BarMoved>>", self._place_size_bar)
        self._size.trace_add("write", self._queue_size_preview)
        self._clear_selection()
        self.bind("<Control-c>", self._copy)
        self.bind("<Control-v>", self._paste)
        self.bind("<Control-d>", self._duplicate)
        self.bind("<Control-a>", self._select_all)
        self.bind("<Delete>", self._delete_selection)
        self.bind("<Escape>", self._escape)
        self.bind("<Motion>", self._motion)
        self.bind("<ButtonPress-3>", self._menu)
        self.bind("<ButtonPress-1>", self._press_left)
        self.bind("<Alt-ButtonPress-1>", lambda event: self._press_left(event, model_only=True))
        self.bind("<ButtonRelease-1>", self._release_left)
        self.bind("<Leave>", self._leave)
        self.bind("<B1-Motion>", self._drag)
        viewport.bind("<Configure>", self._redraw, add="+")
        self.bind("<Key-n>", lambda event: "break")
        # Drawing coordinates require the final face-on camera.
        for gesture in ("<MouseWheel>", "<ButtonPress-2>", "<Shift-ButtonPress-1>", "<Key-f>"):
            self.bind(gesture, self._wait_for_plane)
        viewport.bind("<<CameraChanged>>", self._camera_changed, add="+")

    @property
    def active(self):
        return self.operation_id is not None

    @property
    def has_draft(self):
        if self._dimension_index is not None:
            return True
        return bool(self._pending) or self._press is not None or (self.anchor is not None and self.tool != "line")

    def create_sketch(self, pick=None, *, plane=None):
        try:
            ref = coincident_plane(pick.solid_id, pick.shape) if pick else {"type": "datum", "name": plane}
            op_id = self.session.create_sketch(ref)
        except (OSError, RuntimeError, ValueError) as exc:
            messagebox.showerror("Cannot create sketch", str(exc), parent=self.master)
            return
        self.refresh()
        self.enter(op_id, pick.shape if pick else None)

    def enter(self, operation_id, face=None):
        from OCP.Graphic3d import Graphic3d_Camera

        frame = self.frame
        self.operation_id = operation_id
        self.session.editing_sketch = operation_id
        self._needs_loop = operation_id in self.session.extruded_profiles
        self.tree.select_operation(operation_id)
        self.plane = self.session.result.profiles[operation_id].plane
        self._projected = self.session.sketch_references(operation_id)
        self._camera = Graphic3d_Camera(frame.view.Camera())
        frame.menu.cancel()
        frame.context.ClearDetected(False)
        frame.select_owner(None)
        # The tree gets first refusal. Intercept drawing gestures before orbit and picking.
        tags = list(frame.bindtags())
        tags.insert(tags.index(str(frame)), str(self))
        frame.bindtags(tags)
        self.lines = SketchLines(frame, self.plane)
        frame.focus_set()
        frame.configure(cursor="crosshair")
        self.name = self.session.model.get_operation(self.operation_id)["name"]
        self.units = self.session.model.metadata.get("units", "mm")
        self._load_profile()
        # The idle outline supplies the initial camera bounds.
        frame.camera.frame_sketch(self.plane, face)
        frame.hide_profile(self.operation_id)
        self._redraw()

    def _load_profile(self):
        parameters = self.session.sketch_parameters(self.operation_id)
        geometry = parameters["geometry"]
        self._geometry = [*geometry, *self._projected]
        self._constraints = bind_constraints(geometry, parameters.get("constraints", []), self._projected)
        self._free = mobility(self._geometry, self._constraints)
        self._clear_selection()
        self._local_count = len(geometry)

    def _refresh_profile(self):
        self.refresh()
        self.frame.hide_profile(self.operation_id)
        self._load_profile()
        self._redraw()

    def _close(self, event):
        self._hide_size_bar()
        super()._close(event)

    def commands(self):
        sketch = {"Finish": self.finish}
        if self._selected_corner():
            sketch["Fillet"] = self._open_fillet
        return {
            "Shapes": {
                "Line": lambda: self._set_tool("line"),
                "Arc": lambda: self._set_tool("arc"),
                "Circle": ShapeCommand(self._set_tool, "circle"),
                "Square": ShapeCommand(self._set_tool, "square"),
                "Rectangle": ShapeCommand(self._set_tool, "rectangle"),
                "Polygon": self._polygon_prompt,
            },
            "Sketch": sketch,
        }

    def _local(self, x, y):
        point = self.frame.probe(x, y, plane=self.plane)
        if point is None:
            raise ValueError("The sketch plane is edge-on.")
        local = self.plane.to_local_coords(point)
        return local.X, local.Y

    def _screen(self, point):
        return self.frame.view.Convert(*self.plane.from_local_coords((*point, 0)))

    def _point(self, x, y):
        if self._press:
            px, py, starting = self._press
            if starting and max(abs(x-px), abs(y-py)) < self.settings["drag_threshold_px"]:
                return self.anchor, self._anchor_hit
        local = self._local(x, y)
        hit = self._snap_index.find((x, y), local, self.settings["snap_distance_px"], anchor=self.anchor)
        if hit and self.anchor is not None and self.tool == "square":
            # A square's second corner must lie on its diagonal.
            entity = self._entity(hit.point)
            if min(math.dist(hit.point, p) for p in points(entity).values()) > 1e-6:
                hit = None
        return (hit.point if hit else local), hit

    def _entity(self, end):
        return make_entity(self.tool, self.modes.get(self.tool), self.anchor, end)

    def _wait_for_plane(self, event):
        if self.frame.camera.moving and not self.frame.camera.zooming:
            return "break"

    def _menu(self, event):
        if self._dimension_index is not None:
            return self._cancel_size()
        if self._wait_for_plane(event):
            return "break"
        self.frame.camera.stop()
        # Drawing commands use the plane, so avoid highlighting the solid beneath it.
        self.frame.focus_set()
        self.frame.menu.open(event.x, event.y, self.frame.selection)
        return "break"

    def _set_tool(self, tool, mode=None):
        self._hide_size_bar()
        self._clear_selection()
        if mode is not None:
            self.modes[tool] = mode
        self._pending.clear()
        self._pending_links.clear()
        self._anchor_hit = self._arc_start = self._start_hit = None
        self.tool = tool
        self._press = self.anchor = None
        self._redraw()

    def _polygon_prompt(self):
        self._set_tool(None)
        self._dimension_index = -1
        self._size_items = self._constraints
        self._size_error = ""
        self._show_input("Polygon", self.sides, "sides")

    def _preview_at_pointer(self):
        frame = self.frame
        self._preview(frame.winfo_pointerx() - frame.winfo_rootx(),
                      frame.winfo_pointery() - frame.winfo_rooty())

    def _drag(self, event):
        # Keep orbit locked, even if the user changes Shift during a drag.
        if self.frame.pan_drag(event):
            return "break"
        if self._moving:
            self._drag_selection(event)
        elif self._press is not None:
            self._preview(event.x, event.y)
        return "break"

    def _motion(self, event):
        if self._dimension_index is not None or self._wait_for_plane(event):
            return "break"
        if event.state & 0x0700:
            return
        if self.tool:
            self._preview(event.x, event.y)
        else:
            self._hover_action(event.x, event.y, model_only=bool(event.state & 0x20000),
                               pairing=bool(event.state & 4))
        return "break"

    def _leave(self, event):
        self._pointer = None
        self.delete("tool")
        self.delete("snap")
        if (self._hovered is not None or self._under_pointer) and self._dimension_index is None:
            self._hovered = self._under_pointer = None
            self._draw_constraints()

    def _preview(self, x, y):
        self.delete("tool")
        self.delete("preview")
        self.delete("snap")
        draw_badge(self, self.tool, x, y)
        end, hit = self._point(x, y)
        if self.anchor is None or end == self.anchor:
            if hit:
                draw_snap(self, self._screen, hit, self._snap_index.geometry)
            return

        if self.tool == "arc" and self._arc_start is None:
            entity = make_entity("circle", "centred", self.anchor, end)
            self.stroke(entity, theme.MODEL, 1, (5, 3), tags="preview")
            self.create_line(self._screen(self.anchor), self._screen(end), fill=theme.MINT, tags="preview")
            self._hint(f"Click arc start   ·   R {entity['radius']:.2f} {self.units}")
        elif self.tool in ("polygon", "rectangle", "square"):
            try:
                edges, _ = shape_lines(self.tool, self.modes.get(self.tool), self.anchor, end, sides=self.sides)
            except ValueError:
                return
            for edge in edges:
                self.stroke(edge, theme.MINT, tags="preview")
            if self.tool == "polygon":
                size = f"{self.sides} sides   ·   R {math.dist(self.anchor, end):.2f}"
            else:
                box = self._entity(end)
                size = f"{box['width']:.2f} × {box['height']:.2f}"
            self._hint(f"{size} {self.units}   ·   Click to place")
        elif self.tool == "arc":
            try:
                arc = centre_arc(self.anchor, self._arc_start, end)
            except ValueError:
                self._hint("Click a different end direction")
                return
            self.stroke(arc, theme.MINT, tags="preview")
            self.create_line(self._screen(self._arc_start), self._screen(self.anchor), self._screen(arc["end"]),
                             fill=theme.MODEL, dash=(4, 3), tags="preview")
            self._hint("Click arc end   ·   Anticlockwise from start")
        else:
            entity = self._entity(end)
            size = draw_preview(self, self.tool, self.modes.get(self.tool), self._screen,
                                self.anchor, end, entity)
            self._hint(f"{size} {self.units}    ·    Click to place")
        if hit:
            draw_snap(self, self._screen, hit, self._snap_index.geometry)

    def _placement(self, end, hit, index):
        """Persist every shape, including its snap links, as a single edit."""
        geometry = self._snap_index.geometry
        if self.tool == "arc":
            arc = centre_arc(self.anchor, self._arc_start, end)
            picks = [("centre", self._anchor_hit), ("start", self._start_hit)]
            if math.dist(end, arc["end"]) <= 1e-6:
                picks.append(("end", hit))
            links = [{"type": snap.kind, "refs": [[index, part], snap.target(geometry)]}
                     for part, snap in picks if snap]
            return [arc], links
        if self.tool in ("square", "rectangle", "polygon"):
            mode = self.modes.get(self.tool)
            edges, links = shape_lines(self.tool, mode, self.anchor, end, sides=self.sides, base=index)
            if hit:
                vertex = index if self.tool == "polygon" else index + 2
                links.append({"type": hit.kind, "refs": [[vertex, "start"], hit.target(geometry)]})
            if self._anchor_hit:
                first = self._anchor_hit
                if mode == "corner":
                    links.append({"type": first.kind, "refs": [[index, "start"], first.target(geometry)]})
                else:
                    refs = [[index+i, "start"] for i in range(len(edges))]
                    links.append({"type": "centre_snap", "kind": first.kind,
                                  "refs": [*refs, first.target(geometry)]})
            return edges, links

        entity = self._entity(end)
        links = placement_links(geometry, index, entity, self.anchor, end, self._anchor_hit, hit)
        return [entity], links

    def _press_left(self, event, *, model_only=False):
        if self._wait_for_plane(event):
            return "break"
        self.frame.camera.stop()
        if event.state & 1:
            return  # Shift + left drag pans.
        if self._dimension_index is not None:
            return self._cancel_size()
        self.frame.focus_set()
        self.frame.menu.cancel()
        if not self.tool:
            self._select(event, model_only=model_only)
            return "break"
        starting = self.anchor is None
        if starting:
            self.anchor, self._anchor_hit = self._point(event.x, event.y)
        self._press = event.x, event.y, starting
        self._preview(event.x, event.y)
        return "break"

    def _release_left(self, event):
        if self._moving:
            self._drag_selection(event)
            self._moving = None
            if self._target:
                self._commit(self._drag_items, self._target)
            return "break"
        if self._press is None:
            return  # A pan still needs the viewport's release handler.
        x, y, starting = self._press
        self._press = None
        # Allow a little jitter on the first click. A deliberate drag places immediately.
        if starting and max(abs(event.x-x), abs(event.y-y)) < self.settings["drag_threshold_px"]:
            return "break"
        end, hit = self._point(event.x, event.y)
        if math.dist(self.anchor, end) <= 1e-6:
            return "break"
        if self.tool == "arc" and self._arc_start is None:
            self._arc_start, self._start_hit = end, hit
            self._hint("Click arc end   ·   Anticlockwise from start")
            return "break"
        index = self._local_count + len(self._pending)
        try:
            entities, links = self._placement(end, hit, index)
        except ValueError as exc:
            self._hint(str(exc))
            return "break"
        # Extrusions require a complete profile, so stage line segments up to loop closure.
        if self.tool == "line" and self._needs_loop:
            entity = entities[0]
            if not self._pending or end != tuple(self._pending[0]["start"]):
                self._pending.append(entity)
                self._pending_links.extend(links)
                self.anchor = end
                self._anchor_hit = Snap("coincident", (index, "end"), end)
                self._redraw()
                return "break"
            if len(self._pending) < 2:
                return "break"
        try:
            self.session.add_entities(self.operation_id, [*self._pending, *entities],
                                      links=[*self._pending_links, *links])
        except (OSError, RuntimeError, ValueError) as exc:
            messagebox.showerror(f"Cannot place {self.tool}", str(exc), parent=self.master)
            return "break"
        self._pending.clear()
        self._pending_links.clear()
        self._arc_start = self._start_hit = None
        self.anchor = end if self.tool == "line" else None
        self._anchor_hit = Snap("coincident", (index, "end"), end) if self.tool == "line" else None
        self._refresh_profile()
        return "break"

    def _escape(self, event):
        if self._dimension_index is not None:
            return self._cancel_size()
        if self.frame.menu.active:
            return  # Let the wheel consume this Escape.
        if self.tool:
            self._set_tool(None)
        elif self._selected or self._moving:
            self._clear_selection()
            self._redraw()
        else:
            self.finish()
        return "break"

    def _camera_changed(self, event):
        if self.active:
            self._redraw()
            if self._pointer and not self._wait_for_plane(event):
                x, y, model_only, pairing = self._pointer
                self._hover_action(x, y, model_only=model_only, pairing=pairing)
            self.paint(redraw=False)

    def _redraw(self, event=None):
        if not self.active:
            return
        self.delete("all")
        # Keep staged line indices identical to the eventual document order.
        geometry = [*self._geometry[:self._local_count], *self._pending, *self._projected]
        self._snap_index = SnapIndex(geometry, self._screen)
        self.create_text(self.winfo_width()/2, 30, tags="hint",
                         font=("Segoe UI", 10, "bold"), fill=theme.TEXT)
        if self.tool:
            # Construction geometry has no profile edges in the solid view.
            # Keep it visible while drawing to its snap targets.
            overlay.draw(self, self._screen, self._geometry, [], self._free, [], None, [], None)
            for segment in self._pending:
                self.stroke(segment, theme.MINT, tags="pending")
            if self.settings["snap_distance_px"] > 0:
                for (x, y), node in self._snap_index.nodes:
                    if node.kind == "midpoint":
                        continue
                    self.create_oval(x-3, y-3, x+3, y+3, fill=theme.MINT, outline=theme.INK, tags="node")
            first = "start" if self.tool == "line" else (
                "corner" if self.modes.get(self.tool) == "corner" else "centre")
            if self.tool == "arc":
                pick = "centre" if self.anchor is None else "start" if self._arc_start is None else "end"
                self._hint(f"Pick arc {pick}   ·   Centre, start, end")
            elif self.tool == "polygon":
                self._hint(f"{self.sides} sides   ·   Pick centre, then a vertex")
            else:
                self._hint(f"Click {first} or drag")
            self._preview_at_pointer()
        else:
            self._draw_constraints()

    def _clear_selection(self):
        self._pointer = None
        self._under_pointer = None
        self._last_button = False
        self._selected = []
        self._relations = {}
        self._hits = []
        self._hovered = self._popup = self._moving = self._target = None
        self._drag_items = None
        self._trial = None

    def _selected_entities(self):
        """Only whole, local sketch entities can be changed or removed."""
        if any(part != "body" or i >= self._local_count for i, part in self._selected):
            return set()
        return {i for i, _ in self._selected}

    def _selected_corner(self):
        pair = sorted(self._selected_entities())
        if len(pair) == 2 and corner(self._geometry, *pair):
            return pair
        return None

    def _draw_constraints(self):
        self.delete("snap")
        self.delete("constraint")
        items = self._constraints if self._dimension_index is None else self._size_items
        options = list(self._relations)
        selected = self._selected_entities()
        if self._popup and self._selected_corner():
            options.insert(0, "fillet")
        if self._popup and selected:
            options.extend(("construction", "delete"))
        self._hits = overlay.draw(
            self, self._screen, self._trial or self._geometry, items,
            self._free, self._selected, self._hovered, options, self._screen(self._popup) if self._popup else None,
            pointed=self._under_pointer,
        )
        if self._dimension_index is not None:
            if self._dimension_index == -1:
                self._place_size_bar()
                self._hint("Enter the number of sides   ·   Minimum 3   ·   Enter applies")
            else:
                self._place_size_bar()
                self._hint(self._size_error or "Enter a size in mm   ·   Enter applies   ·   Esc cancels")
            return
        if self._geometry:
            prompt = "Blue can move   ·   Ctrl-click a second item   ·   Right-drag for shapes"
            if self._projected:
                prompt = "Teal model edges   ·   Ctrl-click to pair   ·   Alt-click through sketch"
            if self._selected:
                prompt = "Drag to move   ·   Ctrl-click to pair   ·   Esc clears selection"
                if self._selected_entities():
                    prompt = "Drag to move   ·   Ctrl-click to pair   ·   Delete removes geometry"
                elif "source" in self._geometry[self._selected[0][0]]:
                    prompt = "Model reference   ·   Ctrl-click sketch geometry   ·   Esc clears selection"
            if self._hovered is not None:
                item = self._constraints[self._hovered]
                action = "Click to edit · Delete to remove" if "value" in item else "Click to remove"
                prompt = f"{self._dimension_title(item['type'], item['refs'])}   ·   {action}"
            self._hint(prompt)
        else:
            self._hint("Right-drag for shapes")

    def _action(self, px, py):
        for x, y, w, h, action in reversed(self._hits):
            if x <= px <= x+w and y <= py <= y+h:
                return action
        return None

    def _probe(self, x, y, *, model_only=False, pairing=False):
        """Ctrl-picking must reach the next edge even through a constraint badge."""
        action = None if model_only or pairing else self._action(x, y)
        if action is not None:
            return action, None
        point = self._local(x, y)
        ref = overlay.pick(self._geometry, point, self.frame.view.Convert(1), external_only=model_only)
        return None, ref

    def _hover_action(self, x, y, *, model_only=False, pairing=False):
        self._pointer = x, y, model_only, pairing
        action, ref = self._probe(x, y, model_only=model_only, pairing=pairing)
        hovered = action if isinstance(action, int) else None
        if (hovered, ref) != (self._hovered, self._under_pointer):
            self._hovered, self._under_pointer = hovered, ref
            self._draw_constraints()
        if action == "fillet":
            self._hint("Fillet   ·   Trim the corner and set its tangent arc radius")
        elif action == "construction":
            self._hint("Toggle construction geometry   ·   Dashed guides stay available for snaps")
        elif action == "delete":
            self._hint("Delete selected sketch geometry and its attached constraints")
        elif isinstance(action, str):
            self._hint(self._dimension_title(action, self._relations[action]))
        elif action is None and self._last_button:
            self._draw_constraints()
        self._last_button = isinstance(action, str)

    def _select(self, event, *, model_only=False):
        action, ref = self._probe(event.x, event.y, model_only=model_only, pairing=bool(event.state & 4))
        if action == "fillet":
            self._open_fillet()
            return
        if action == "construction":
            self._apply_edit(self.session.toggle_construction, self._selected_entities())
            return
        if action == "delete":
            self._delete_selection()
            return
        if isinstance(action, int):
            self._edit_constraint(action)
            return
        if isinstance(action, str):
            self._add_constraint(action)
            return
        previous = self._selected
        self._clear_selection()
        if ref:
            if event.state & 4 and previous:
                self._selected = [item for item in previous if item != ref]
                if ref not in previous:
                    self._selected = [*previous, ref]
            else:
                self._selected = [ref]
                if "source" not in self._geometry[ref[0]]:
                    self._moving = ref, (event.x, event.y)
            self._popup = self._local(event.x, event.y)
            self._relations = choices(self._geometry, self._selected, self._constraints)
            operands = next(iter(self._relations.values()), [])
            if "radius" in self._relations and (ref[0], "radius") not in self._free:
                self._relations.clear()
            elif not any(tuple(r) in self._free for r in operands):
                self._relations.clear()
        self._draw_constraints()

    def _drag_selection(self, event):
        ref, origin = self._moving
        cursor = event.x, event.y
        if self._target is None and math.dist(origin, cursor) < self.settings["drag_threshold_px"]:
            return
        i, part = ref
        entity = self._geometry[i]
        target = self._local(*cursor)
        hit = None
        if part != "body" and ref in self._free:
            hit = self._snap_index.find(cursor, target, self.settings["snap_distance_px"], exclude=i)
            if hit and hit.kind not in choices(self._geometry, [ref, hit.ref], self._constraints):
                hit = None
        if part == "body" and entity["type"] != "circle":
            if entity["type"] == "line":
                centre = [(a+b)/2 for a, b in zip(entity["start"], entity["end"])]
            else:
                centre = entity.get("centre") or entity["mid"]
            target = [c + end - start for c, end, start in zip(centre, target, self._local(*origin))]
        self._popup = None
        self._drag_items = self._constraints
        if hit:
            self._drag_items = [*self._constraints, {"type": hit.kind, "refs": [list(ref), list(hit.ref)]}]
            target = hit.point
        self._target = ref, target
        try:
            self._trial = solve(self._geometry, self._drag_items, self._target)
        except ValueError as exc:
            self._target = self._trial = None
            self._draw_constraints()
            self._hint(str(exc))
            return
        self._draw_constraints()
        if hit:
            draw_snap(self, self._screen, hit, self._geometry)

    def _dimension_title(self, kind, refs):
        if (kind == "distance" and refs[0][0] == refs[1][0]
                and self._geometry[refs[0][0]]["type"] == "line"):
            return "Length"
        return overlay.LABELS[kind]

    def _polygon_prompt(self):
        self._set_tool(None)
        self._dimension_index = -1
        self._size_items = self._constraints
        self._size_error = ""
        self._show_input("Polygon", self.sides, "sides")

    def _open_fillet(self):
        pair = self._selected_corner()
        if not pair:
            return
        joint = corner(self._geometry, *pair)
        radius = min(5.0, joint.limit / 4)
        try:
            geometry, items = self._fillet_preview(pair, radius)
        except ValueError as exc:
            self._hint(str(exc))
            return
        self._clear_selection()
        self._fillet_pair = pair
        self._trial, self._size_items = geometry, items
        self._dimension_index = self._hovered = len(items) - 1
        self._size_error = ""
        self._show_input("Fillet radius", radius, "mm")

    def _fillet_preview(self, pair, radius):
        # Introducing the arc shifts projected indices. Save model selectors
        # first, then bind them against the extended local geometry.
        geometry = self._geometry[:self._local_count]
        saved = stored_constraints(self._geometry, self._constraints)
        trimmed, links = fillet(geometry, saved, *pair, radius)
        items = bind_constraints(trimmed, links, self._projected)
        return [*trimmed, *self._projected], items

    def _open_dimension(self, items, index):
        self._clear_selection()
        self._dimension_index = self._hovered = index
        self._size_items = items
        self._size_error = ""
        item = items[index]
        self._show_input(self._dimension_title(item["type"], item["refs"]), item["value"], "mm")

    def _show_input(self, title, value, units):
        bar = self._size_bar
        bar.title.configure(text=title)
        bar.units.configure(text=units)
        self._size.set(f"{value:.12g}")
        self._draw_constraints()
        bar.entry.focus_set()
        bar.entry.selection_range(0, tk.END)

    def _place_size_bar(self, event=None):
        if self._dimension_index is None:
            return
        width, height = self.winfo_width(), self.winfo_height()
        bar = self._size_bar
        x, y, w, h = next((hit[:4] for hit in self._hits if hit[4] == self._dimension_index),
                          (width/2, height/2, 0, 0))
        top = y + h + 12
        if top + bar.winfo_reqheight() > height - 4:
            top = y - bar.winfo_reqheight() - 12
        bar.show(width, height, x + (w - bar.winfo_reqwidth())/2, top)

    def _queue_size_preview(self, *_):
        if self._dimension_index in (None, -1):
            return
        if self._dimension_job is not None:
            self.after_cancel(self._dimension_job)
        self._dimension_job = self.after(80, self._preview_size)

    def _preview_size(self):
        self._dimension_job = None
        try:
            value = float(self._size.get())
            if not math.isfinite(value) or value <= 0:
                raise ValueError
        except ValueError:
            self._size_error = "Enter a positive size in mm."
        else:
            items = self._size_items.copy()
            index = self._dimension_index
            items[index] = {**items[index], "value": value}
            try:
                if self._fillet_pair:
                    self._trial, items = self._fillet_preview(self._fillet_pair, value)
                else:
                    self._trial = solve(self._geometry, items)
            except (ValueError, RuntimeError, OverflowError) as exc:
                self._size_error = str(exc)
            else:
                self._size_items = items
                self._size_error = ""
        self._draw_constraints()

    def _apply_size(self, event=None):
        if self._dimension_index is None:
            return "break"
        if self._dimension_index == -1:
            try:
                sides = int(self._size.get())
                if sides < 3:
                    raise ValueError
            except ValueError:
                self._hint("Enter a whole number of sides, at least 3.")
                self._size_bar.entry.selection_range(0, tk.END)
                return "break"
            self.sides = sides
            self._set_tool("polygon")
            return "break"
        if self._dimension_job is not None:
            self.after_cancel(self._dimension_job)
            self._preview_size()
        if not self._size_error:
            if self._fillet_pair:
                self._apply_edit(self.session.fillet_corner, *self._fillet_pair, self._size_items[-1]["value"])
            else:
                self._commit(self._size_items)
        return "break"

    def _hide_size_bar(self):
        if self._dimension_index is None:
            return
        if self._dimension_job is not None:
            self.after_cancel(self._dimension_job)
        self._dimension_job = self._dimension_index = self._size_items = None
        self._fillet_pair = None
        self._size_bar.hide()
        self.frame.focus_set()

    def _cancel_size(self, event=None):
        self._hide_size_bar()
        self._clear_selection()
        self._redraw()
        return "break"

    def _add_constraint(self, kind):
        refs = self._relations[kind]
        item = {"type": kind, "refs": refs}
        if kind == "fix":
            i, part = refs[0]
            item["point"] = list(points(self._geometry[i])[part])
        if kind in DIMENSIONS:
            item["value"] = measure(self._geometry, refs)
            self._open_dimension([*self._constraints, item], len(self._constraints))
            return
        self._commit([*self._constraints, item])

    def _edit_constraint(self, index):
        items = self._constraints.copy()
        item = items[index]
        if "value" in item:
            self._open_dimension(items, index)
        else:
            self._remove_constraint(index=index)

    def _select_all(self, event):
        if not self.tool and self._dimension_index is None:
            self._clear_selection()
            self._selected = [(i, "body") for i in range(self._local_count)]
            self._draw_constraints()
        return "break"

    def _copy(self, event=None):
        if self.tool or self._dimension_index is not None:
            return "break"
        selected = self._selected_entities()
        if not selected:
            self._hint("Select one or more sketch outlines to copy")
            return "break"
        self._clipboard.copy(self._geometry, self._constraints, selected)
        self._paste_count = 0
        self._hint(f"Copied {len(selected)}   ·   Ctrl+V pastes a copy")
        return "break"

    def _duplicate(self, event):
        if self._selected_entities() and not self.tool and self._dimension_index is None:
            clip = SketchClipboard()
            clip.copy(self._geometry, self._constraints, self._selected_entities())
            self._insert_copy(clip, 1)
        return "break"

    def _paste(self, event):
        if not self.tool and self._dimension_index is None:
            self._insert_copy(self._clipboard, self._paste_count+1)
        return "break"

    def _insert_copy(self, clipboard, count):
        base = self._local_count
        pixel = self.frame.view.Convert(1)
        step = clipboard.spacing(pixel) * count
        try:
            entities, links = clipboard.paste(base, (step, -16*pixel*count))
        except ValueError as exc:
            self._hint(str(exc))
            return
        if self._apply_edit(self.session.add_entities, entities, links=links):
            if clipboard is self._clipboard:
                self._paste_count = count
            self._selected = [(i, "body") for i in range(base, base+len(entities))]
            self._draw_constraints()

    def _delete_selection(self, event=None):
        if self._dimension_index is not None or self.tool or self.frame.menu.active:
            return "break"
        if event is not None and self._hovered is not None:
            return self._remove_constraint(index=self._hovered)
        indices = self._selected_entities()
        if indices:
            self._apply_edit(self.session.delete_entities, indices)
        return "break"

    def _remove_constraint(self, *, index):
        if self._dimension_index is not None:
            return "break"
        items = self._constraints.copy()
        items.pop(index)
        self._commit(items)
        return "break"

    def _commit(self, constraints, drag=None):
        self._apply_edit(self.session.set_constraints, constraints, drag, projected=self._projected)

    def _apply_edit(self, change, *args, **kwargs):
        try:
            change(self.operation_id, *args, **kwargs)
        except (OSError, RuntimeError, ValueError, OverflowError) as exc:
            if self._dimension_index is not None:
                self._size_error = str(exc)
                self._draw_constraints()
                self._size_bar.entry.focus_set()
                return
            self._clear_selection()
            self._redraw()
            messagebox.showerror("Cannot change sketch", str(exc), parent=self.master)
            return
        self._hide_size_bar()
        self._refresh_profile()
        return True

    def _hint(self, prompt):
        if self.tool:
            label = self.tool.title()
            if self.tool in self.modes:
                mode = "Centred" if self.modes[self.tool] == "centred" else "Corner to corner"
                label = f"{label} · {mode}"
            instruction = "Close loop to save · Esc discards draft" if self._pending else "Esc clears tool"
            text = f"{self.name}    ·    {label}    ·    {prompt}    ·    {instruction}"
        elif self._dimension_index is not None:
            text = prompt
        else:
            text = f"{self.name}    ·    {prompt}    ·    Esc to finish"
        self.itemconfigure("hint", text=text)
        self._backdrop()

    def _backdrop(self):
        self.delete("panel")
        x1, y1, x2, y2 = self.bbox("hint")
        self.create_rectangle(x1-12, y1-6, x2+12, y2+6, fill=theme.PANEL, outline=theme.BORDER, tags="panel")
        self.tag_raise("hint")

    def finish(self, *, switching=False):
        if not self.active:
            return
        self._hide_size_bar()
        frame = self.frame
        frame.menu.cancel()
        frame.bindtags(tuple(tag for tag in frame.bindtags() if tag != str(self)))
        frame.configure(cursor="")
        self.delete("all")
        self.clear_scene()
        self.session.editing_sketch = None
        self.operation_id = self.tool = self.anchor = self._press = None
        self._clear_selection()
        self._arc_start = self._start_hit = None
        self._snap_index = self._anchor_hit = None
        self._pending.clear()
        self._pending_links.clear()
        if not switching:
            self.refresh()
            frame.camera.restore(self._camera)
        self._camera = None
