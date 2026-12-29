"""Layout for the active sketch. All visible primitives belong to the OCCT view."""
import tkinter as tk
from dataclasses import dataclass
from tkinter.font import Font

from . import decoration
from .painter import Painter


@dataclass(eq=False)
class Item:
    kind: str
    coords: tuple
    options: dict
    tags: tuple


class SketchScene(tk.Frame):
    """Use an unmapped binding target for gestures and batch native redraws."""

    def __init__(self, parent, viewport):
        super().__init__(parent, takefocus=False)
        self.frame = viewport
        self.painter = Painter(viewport)
        self.items = []
        self._fonts = {}
        self._paint_job = None
        viewport.bind("<<ViewportClosing>>", self._close, add="+")

    def _close(self, event):
        if self.active:
            self.clear_scene()

    def winfo_width(self):
        return self.frame.winfo_width()

    def winfo_height(self):
        return self.frame.winfo_height()

    def _invalidate(self):
        if self._paint_job is None:
            self._paint_job = self.after_idle(self.paint)

    def paint(self, *, redraw=True):
        if self._paint_job is not None:
            self.after_cancel(self._paint_job)
            self._paint_job = None
        if not self.active:
            return
        paths = [item.coords for item in self.items if item.kind == "stroke"]
        self.lines.update(paths, self.frame.view.Convert(1))
        self.painter.clear()
        decoration.draw((item for item in self.items if item.kind != "stroke"), self.painter)
        self.painter.flush()
        if redraw:
            self.frame.view.Redraw()

    def clear_scene(self):
        if self._paint_job is not None:
            self.after_cancel(self._paint_job)
            self._paint_job = None
        self.items.clear()
        self.painter.clear()
        self.lines.clear()

    def _add(self, kind, coords, tags, **style):
        item = Item(kind, coords, style, (tags,) if isinstance(tags, str) else tags)
        self.items.append(item)
        self._invalidate()
        return item

    def stroke(self, entity, colour, width=2, dash=None, *, tags):
        self._add("stroke", (entity, colour, width, dash), tags)

    def create_line(self, *coords, tags, **style):
        flat = tuple(v for p in coords for v in (p if isinstance(p, (tuple, list)) else (p,)))
        return self._add("line", flat, tags, **style)

    def create_oval(self, *coords, tags, **style):
        return self._add("oval", coords, tags, **style)

    def create_polygon(self, *coords, tags, **style):
        return self._add("polygon", coords, tags, **style)

    def create_rectangle(self, *coords, tags, **style):
        return self._add("rectangle", coords, tags, **style)

    def create_text(self, *coords, tags, **style):
        return self._add("text", coords, tags, **style)

    def find_withtag(self, tag):
        return [item for item in self.items if tag in item.tags]

    def delete(self, target):
        if target == "all":
            self.items.clear()
        else:
            self.items = [i for i in self.items if target is not i and target not in i.tags]
        self._invalidate()

    def _item(self, target):
        return self.find_withtag(target)[0] if isinstance(target, str) else target

    def tag_raise(self, target):
        item = self._item(target)
        self.items.remove(item)
        self.items.append(item)

    def tag_lower(self, item, before):
        self.items.remove(item)
        self.items.insert(self.items.index(before), item)

    def itemconfigure(self, target, **style):
        self._item(target).options.update(style)
        self._invalidate()

    def coords(self, item, x, y):
        item.coords = x, y

    def move(self, item, dx, dy):
        x, y = item.coords
        item.coords = x+dx, y+dy

    def bbox(self, target):
        """Measure labels in the same pixels used for native text and hit boxes."""
        item = self._item(target)
        spec = item.options["font"]
        if spec not in self._fonts:
            self._fonts[spec] = Font(root=self, font=spec)
        font = self._fonts[spec]
        x, y = item.coords
        w = font.measure(item.options.get("text", "")) / 2 + 1
        h = font.metrics("linespace") / 2
        return x-w, y-h, x+w, y+h
