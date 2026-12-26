"""A marking menu with optional command choices above the native 3D window."""
import math
import tkinter as tk
from collections.abc import Mapping
from tkinter import font

from ..selection.selection_state import SelectionState
from ..window.transparent_overlay import make_transparent
from .icons import draw_icon

# Clockwise angles in screen coordinates. Keep these directions stable across contexts.
DIRECTIONS = {"Sketch": -90, "Tree": -90, "View": 0, "Shapes": 0, "Select": 90, "Measure": 180}
CENTRE, INNER, OUTER, CHOICES = 27, 102, 190, 285


def _choices(action):
    choices = getattr(action, "choices", None)
    return choices if isinstance(choices, Mapping) else {}


def _sectors(commands, direction, span=90):
    if not commands:
        return
    width = span / len(commands)
    for index, label in enumerate(commands):
        yield label, direction - span / 2 + (index + 0.5) * width, width


def _inside(angle, direction, span):
    return (angle - direction + span / 2) % 360 < span


def hit_test(dx, dy, groups):
    """Return (group, command), adding a choice only over the third ring."""
    radius = math.hypot(dx, dy)
    if radius < CENTRE or radius > CHOICES:
        return None, None
    angle = math.degrees(math.atan2(dy, dx))
    for group, commands in groups.items():
        if not _inside(angle, DIRECTIONS[group], 90):
            continue
        if radius <= INNER:
            return group, None
        for label, direction, span in _sectors(commands, DIRECTIONS[group]):
            if not _inside(angle, direction, span):
                continue
            action = commands[label]
            if radius <= OUTER:
                return group, label if action is not None else None
            choices = _choices(action)
            for choice, centre, width in _sectors(choices, direction, span):
                if _inside(angle, centre, width):
                    return group, label, choice if choices[choice] is not None else None
    return None, None


class RadialMenu(tk.Canvas):
    """Own a single right-drag, from the initial selection snapshot to release."""

    def __init__(self, viewport, commands):
        super().__init__(viewport.master, background="#eeecea", highlightthickness=0,
                         borderwidth=0, takefocus=False)
        make_transparent(self)
        self._viewport = viewport
        self._commands = commands
        self._groups = {}
        self._active = (None, None)
        self._font = font.Font(root=self, family="Segoe UI", size=-13, weight="bold")
        self._scale = 1
        viewport.bind("<B3-Motion>", self._drag)
        viewport.bind("<ButtonRelease-3>", self._release)
        viewport.bind("<FocusOut>", self.cancel, add="+")
        viewport.bind("<Unmap>", self.cancel, add="+")

    @property
    def active(self):
        return bool(self._groups)

    def open(self, x: int, y: int, selection: SelectionState):
        """Resolve commands just once. Dragging across geometry cannot retarget them."""
        self.cancel()
        self._groups = self._commands(selection)
        width, height = self.master.winfo_width(), self.master.winfo_height()
        has_choices = any(_choices(action) for commands in self._groups.values()
                          for action in commands.values())
        outer = CHOICES if has_choices else OUTER
        self._scale = min(self.winfo_fpixels("1i") / 96, (min(width, height) - 4) / (2 * outer))
        if self._scale <= 0 or not self._groups:
            self.cancel()
            return
        self._font.configure(size=-max(8, round(13 * self._scale)))
        self._radius = math.ceil(outer * self._scale) + 1
        # Keep every leaf reachable even when the press is against the viewport edge.
        r = self._radius
        self._origin = x, y
        self._x = max(r, min(width - r, x))
        self._y = max(r, min(height - r, y))
        self._draw()
        self.place(x=self._x - r, y=self._y - r, width=2*r, height=2*r)
        self.tk.call("raise", self._w)  # Canvas.lift raises items inside the widget.

    def _hit(self, event):
        # A stationary release always cancels, including when the wheel shifted inward.
        if math.hypot(event.x - self._origin[0], event.y - self._origin[1]) < CENTRE * self._scale:
            return None, None
        return hit_test((event.x - self._x) / self._scale,
                        (event.y - self._y) / self._scale, self._groups)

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
        if action is not None:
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
            for name, angle, span in _sectors(commands, DIRECTIONS[group]):
                icon = "Tree" if group == "Tree" else name
                self._sector(INNER, OUTER, angle, span, name, name == leaf,
                             icon=icon, enabled=commands[name] is not None)
                if name != leaf:
                    continue
                choices = _choices(commands[name])
                for mode, centre, width in _sectors(choices, angle, span):
                    self._sector(OUTER, CHOICES, centre, width, mode, choice == mode,
                                 enabled=choices[mode] is not None)
        r, size = self._radius, 5 * self._scale
        self.create_oval(r-size, r-size, r+size, r+size, outline="", fill="#00bda9")

    def _sector(self, inner, outer, angle, span, label, active, icon=None, enabled=True):
        def point(radius, degrees):
            radians = math.radians(degrees)
            return (self._radius + radius * self._scale * math.cos(radians),
                    self._radius + radius * self._scale * math.sin(radians))

        steps = math.ceil(span / 3)
        angles = [angle - span / 2 + i * span / steps for i in range(steps + 1)]
        polygon = [point(outer, a) for a in angles] + [point(inner, a) for a in reversed(angles)]
        fill = "#142f40"
        if not enabled:
            fill = "#344550"
            ink = "#a4afb6"
        elif active:
            fill = "#00675f" if inner == CENTRE else "#00c9b1"
            ink = "white" if inner == CENTRE else "#062f33"
        else:
            ink = "white"
        self.create_polygon(polygon, fill=fill, outline="#f7f9f9", width=2)
        x, y = point((inner + outer) / 2, angle)
        if inner == OUTER:
            draw_icon(self, label, x, y - 13 * self._scale, ink, self._scale)
            self.create_text(x, y + 11 * self._scale, text=label.replace(" to ", "\nto "),
                             font=self._font, fill=ink, justify="center")
            return
        draw_icon(self, icon or label, x, y - 10 * self._scale, ink, self._scale)
        width = (75 if inner == CENTRE else min(124, 3 * span)) * self._scale
        text = label if len(label) <= 24 else label[:23] + "…"
        while len(text) > 1 and self._font.measure(text) > width:
            text = text[:-2] + "…"
        self.create_text(x, y + 12 * self._scale, text=text, font=self._font, fill=ink)
