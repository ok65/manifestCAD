"""A marking menu with optional command choices above the native 3D window."""
import math
import tkinter as tk
from collections.abc import Mapping
from tkinter import font

from ..selection.selection_state import SelectionState
from ..window.transparent_overlay import make_transparent
from .icons import draw_icon
from ..theme import BORDER, CANVAS, CONTROL, INK, MINT, MUTED, PANEL, SELECTED, TEXT

# Clockwise angles in screen coordinates. Keep these directions stable across contexts.
DIRECTIONS = {"Sketch": -90, "Tree": -90, "Feature": -90, "Camera": 0, "Shapes": 0,
              "Select": 90, "Measure": 180}
CENTRE, INNER, OUTER, CHOICES = 27, 102, 190, 285
SHAPE_SPAN = 156  # Six 26° tools, each with room for two 13° placement choices.


def _fan(groups, group):
    """Expand only the tool ring. Preserve the central compass and Finish straight up."""
    direction = DIRECTIONS[group]
    if len(groups.get("Shapes", ())) == 6:
        if group == "Shapes":
            return direction, SHAPE_SPAN
        if group in ("Sketch", "Select"):
            overlap = (SHAPE_SPAN - 90) / 2
            return direction + math.copysign(overlap / 2, direction), 90 - overlap
    return direction, 90


def _choices(action):
    if isinstance(action, Mapping):
        return action
    choices = getattr(action, "choices", None)
    return choices if isinstance(choices, Mapping) else {}


def _sectors(commands, direction, span=90):
    if not commands:
        return
    width = span / len(commands)
    for index, label in enumerate(commands):
        yield label, direction - span / 2 + (index + 0.5) * width, width


def _choice_sectors(group, action, direction, span):
    # A submenu owns the whole outer fan. Shape variants share it with other tools.
    if isinstance(action, Mapping):
        direction, span = DIRECTIONS[group], 90
    return _sectors(_choices(action), direction, span)


def _inside(angle, direction, span):
    return (angle - direction + span / 2) % 360 < span


def hit_test(dx, dy, groups):
    """Return (group, command), adding a choice only over the third ring."""
    radius = math.hypot(dx, dy)
    if radius < CENTRE or radius > CHOICES:
        return None, None
    angle = math.degrees(math.atan2(dy, dx))
    for group, commands in groups.items():
        direction, span = (DIRECTIONS[group], 90) if radius <= INNER else _fan(groups, group)
        if not _inside(angle, direction, span):
            continue
        if radius <= INNER:
            return group, None
        for label, centre, width in _sectors(commands, direction, span):
            action = commands[label]
            if radius <= OUTER:
                if _inside(angle, centre, width):
                    return group, label if action is not None else None
                continue
            for choice, target, size in _choice_sectors(group, action, centre, width):
                if _inside(angle, target, size):
                    return group, label, choice if _choices(action)[choice] is not None else None
    return None, None


class RadialMenu(tk.Canvas):
    """Own a single right-drag, from the initial selection snapshot to release."""

    def __init__(self, viewport, commands):
        super().__init__(viewport.master, background=CANVAS, highlightthickness=0,
                         borderwidth=0, takefocus=False)
        make_transparent(self)
        self._viewport = viewport
        self._commands = commands
        self._groups = {}
        self._active = (None, None)
        self._font = font.Font(root=self, family="Segoe UI", size=-13, weight="bold")
        self._scale = 1
        self.bind_gesture(viewport)
        viewport.bind("<FocusOut>", self.cancel, add="+")
        viewport.bind("<Unmap>", self.cancel, add="+")

    def bind_gesture(self, widget):
        """Continue a right-drag on the widget that received the initial press."""
        widget.bind("<B3-Motion>", self._drag)
        widget.bind("<ButtonRelease-3>", self._release)

    @property
    def active(self):
        return bool(self._groups)

    def open(self, x: int, y: int, selection: SelectionState):
        """Resolve commands just once. Dragging across geometry cannot retarget them."""
        self.cancel()
        self._groups = self._commands(selection)
        width, height = self.master.winfo_width(), self.master.winfo_height()
        # Only the right fan reaches the third ring. Blank corners should not
        # push the wheel away from the pointer or shrink it on short screens.
        has_choices = any(_choices(action) for commands in self._groups.values()
                          for action in commands.values())
        outer = CHOICES if has_choices else OUTER
        # Rectangle is the fifth of six commands. Its options extend furthest vertically.
        self._expanded_shapes = len(self._groups.get("Shapes", ())) == 6
        limit = SHAPE_SPAN / 3 if self._expanded_shapes else 45
        vertical = max(OUTER, outer * math.sin(math.radians(limit)))
        self._scale = min(self.winfo_fpixels("1i") / 96, (width - 4) / (outer + OUTER),
                          (height - 4) / (2 * vertical))
        if self._scale <= 0 or not self._groups:
            self.cancel()
            return
        self._font.configure(size=-max(8, round(13 * self._scale)))
        self._radius = math.ceil(outer * self._scale) + 1
        # Keep every leaf reachable even when the press is against the viewport edge.
        r = self._radius
        self._origin = x, y
        margin = math.ceil(OUTER * self._scale) + 1
        half_height = math.ceil(vertical * self._scale) + 1
        self._x = max(margin, min(width - r, x))
        self._y = max(half_height, min(height - half_height, y))
        self._draw()
        self.place(x=self._x - r, y=self._y - r, width=2*r, height=2*r)
        self.tk.call("raise", self._w)  # Canvas.lift raises items inside the widget.

    def _hit(self, event):
        x, y = event.x, event.y
        if getattr(event, "widget", self._viewport) != self._viewport:
            x = event.x_root - self._viewport.winfo_rootx()
            y = event.y_root - self._viewport.winfo_rooty()
        # A stationary release always cancels, including when the wheel shifted inward.
        if math.hypot(x - self._origin[0], y - self._origin[1]) < CENTRE * self._scale:
            return None, None
        return hit_test((x - self._x) / self._scale, (y - self._y) / self._scale, self._groups)

    def _drag(self, event):
        if self.active:
            current = self._hit(event)
            if current != self._active:
                self._active = current
                self._draw()
        return "break"

    def _release(self, event):
        if not self.active:
            return
        group, label, *choice = self._hit(event)
        action = self._groups[group][label] if label is not None else None
        if choice:
            action = _choices(action).get(choice[0])
        self.cancel()
        if callable(action):
            action()
        return "break"

    def cancel(self, event=None):
        if self.active:
            self._viewport.context.ClearDetected(True)
        self.place_forget()
        self.delete("all")
        self._groups = {}
        self._active = (None, None)

    def _draw(self):
        self.delete("all")
        group, leaf, *selected = self._active
        choice = selected[0] if selected else None
        for name in self._groups:
            self._sector(CENTRE, INNER, DIRECTIONS[name], 90, name, name == group)
        if group is not None:
            commands = self._groups[group]
            for name, angle, span in _sectors(commands, *_fan(self._groups, group)):
                icon = "Tree" if group == "Tree" else name
                self._sector(INNER, OUTER, angle, span, name, name == leaf,
                             icon=icon, enabled=commands[name] is not None)
                if name != leaf:
                    continue
                action = commands[name]
                for mode, centre, width in _choice_sectors(group, action, angle, span):
                    icon = mode
                    if group == "Camera":
                        icon = "Finish" if mode.lower() == self._viewport.view_mode else "View " + mode
                    self._sector(OUTER, CHOICES, centre, width, mode, choice == mode,
                                 icon=icon, enabled=_choices(action)[mode] is not None)
        r, size = self._radius, 5 * self._scale
        self.create_oval(r-size, r-size, r+size, r+size, outline="", fill=MINT)

    def _sector(self, inner, outer, angle, span, label, active, icon=None, enabled=True):
        def point(radius, degrees):
            radians = math.radians(degrees)
            return (self._radius + radius * self._scale * math.cos(radians),
                    self._radius + radius * self._scale * math.sin(radians))

        steps = math.ceil(span / 3)
        angles = [angle - span / 2 + i * span / steps for i in range(steps + 1)]
        polygon = [point(outer, a) for a in angles] + [point(inner, a) for a in reversed(angles)]
        fill = CONTROL
        if not enabled:
            fill = PANEL
            ink = MUTED
        elif active:
            fill = SELECTED if inner == CENTRE else MINT
            ink = MINT if inner == CENTRE else INK
        else:
            ink = TEXT
        self.create_polygon(polygon, fill=fill, outline=BORDER, width=2)
        x, y = point((inner + outer) / 2, angle)
        if inner == OUTER and self._expanded_shapes:
            # Keep the icon inboard so the two-line caption fits the narrow wedge.
            draw_icon(self, label, *point(206, angle), ink, self._scale)
            face = self._font
            if label == "Corner to corner":
                face = ("Segoe UI", -max(8, round(11 * self._scale)), "bold")
            self.create_text(*point(247, angle), text=label.replace(" to ", "\nto "),
                             font=face, fill=ink, justify="center")
            return
        if inner == OUTER:
            draw_icon(self, icon or label, x, y - 13 * self._scale, ink, self._scale)
            self.create_text(x, y + 11 * self._scale, text=label.replace(" to ", "\nto "),
                             font=self._font, fill=ink, justify="center")
            return
        if inner == INNER and self._expanded_shapes:
            # Shift the icon and caption together to clear the angled dividers.
            tilt = math.radians(angle)
            x += 12 * self._scale * math.sin(tilt) * math.cos(tilt)
            y -= 2 * self._scale
        draw_icon(self, icon or label, x, y - 10 * self._scale, ink, self._scale)
        width = (75 if inner == CENTRE else min(124, 3 * span)) * self._scale
        text = label if len(label) <= 24 else label[:23] + "…"
        while len(text) > 1 and self._font.measure(text) > width:
            text = text[:-2] + "…"
        self.create_text(x, y + 12 * self._scale, text=text, font=self._font, fill=ink)
