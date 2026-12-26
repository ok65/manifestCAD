"""A compact, read-only operation tree drawn over the native viewport."""
import tkinter as tk
from tkinter import font

from .hierarchy import operation_rows
from .icons import draw_icon


class OperationTree(tk.Canvas):
    """Present the document history without moving the camera or editing the model."""

    def __init__(self, parent, name, operations, cursor, *, background):
        super().__init__(
            parent, background=background, borderwidth=0, highlightthickness=0,
            takefocus=False, cursor="hand2",
        )
        self._label = font.Font(root=self, family="Segoe UI", size=10)
        self._heading = font.Font(root=self, family="Segoe UI", size=10, weight="bold")
        self._step = self._label.metrics("linespace") + 10
        self._margin = self._step // 2
        self._collapsed = set()
        self._selected = None
        self.set_operations(name, operations, cursor)
        self.bind("<ButtonPress-1>", self._click)
        self.bind("<Motion>", self._highlight)
        self.bind("<Leave>", self._leave)
        self.bind("<MouseWheel>", self._scroll)
        parent.bind("<Configure>", self._resize, add="+")

    def set_operations(self, name, operations, cursor):
        """Derive display rows from the complete history, including later features."""
        self._rows = [(None, name, "part", 0, False)]
        for op, depth, inactive in operation_rows(operations, cursor):
            kind = op["type"]
            if kind == "extrude" and op["parameters"].get("mode") == "subtract":
                kind = "cut"
            self._rows.append((op["id"], op["name"], kind, depth + 1, inactive))
        self._branches = {
            row[0] for row, following in zip(self._rows, self._rows[1:])
            if following[3] > row[3]
        }
        self._collapsed.intersection_update(self._branches)
        self._selected = None
        self._draw()

    def toggle(self, event=None):
        """Show or hide only the overlay, keeping its expansion state."""
        if self.winfo_manager():
            self.place_forget()
        else:
            self.place(x=self._margin, y=self._margin)

    def _resize(self, event):
        if event.widget is self.master:
            self._size_to_content()

    def _size_to_content(self):
        space = self.master.winfo_height() - 2 * self._margin
        height = min(self._step * len(self._visible), max(self._step, space))
        width = min(self._width, max(self._step, self.master.winfo_width() - 2 * self._margin))
        self.configure(width=width, height=height)

    def _draw(self):
        self.delete("all")
        self._hover = None
        self._visible = []
        self._width = 0
        collapsed_depth = None
        for row in self._rows:
            op_id, name, _, depth, _ = row
            if collapsed_depth is not None and depth > collapsed_depth:
                continue
            collapsed_depth = depth if op_id in self._collapsed else None
            self._visible.append(row)
            face = self._heading if depth == 0 else self._label
            self._width = max(self._width, (depth + 3) * self._step + face.measure(name))

        step = self._step
        last_top = max(
            (index for index, row in enumerate(self._visible) if row[3] == 1), default=0
        )
        guide = "#b5bcba"
        if last_top:
            self.create_line(step / 2, step, step / 2, (last_top + 0.5) * step, fill=guide)
        for i, (op_id, name, kind, depth, inactive) in enumerate(self._visible):
            x, y = (depth + 0.5) * step, (i + 0.5) * step
            if depth:
                start = y - step / 2 if depth == 2 else y
                end = x - step / 3 if op_id in self._branches else x + step / 4
                self.create_line(x - step, start, x - step, y, end, y, fill=guide)
            if op_id in self._branches:
                self._chevron(x, y, op_id in self._collapsed)
            fill = "#c6e5df" if op_id is not None and op_id == self._selected else ""
            self.create_rectangle(x + step / 3, y - step / 2 + 1, self._width, y + step / 2 - 1,
                                  fill=fill, outline="", tags=f"row{i}")
            colour = "#848b8c" if inactive else "#223336"
            draw_icon(self, x + step * 0.75, y, step * 0.68, kind,
                      colour if inactive else "#087769")
            self.create_text(x + step * 1.35, y, anchor="w", text=name, fill=colour,
                             font=self._heading if depth == 0 else self._label)

        self.configure(scrollregion=(0, 0, self._width, len(self._visible) * step),
                       yscrollincrement=step)
        self._size_to_content()

    def _chevron(self, x, y, closed):
        d = self._step * 0.15
        if closed:
            points = (x-d/2, y-d, x+d/2, y, x-d/2, y+d)
        else:
            points = (x-d, y-d/2, x, y+d/2, x+d, y-d/2)
        self.create_line(*points, width=2, fill="#48585a", capstyle=tk.ROUND, joinstyle=tk.ROUND)

    def _row_at(self, event):
        index = int(self.canvasy(event.y) // self._step)
        return index if 0 <= index < len(self._visible) else None

    def _click(self, event):
        index = self._row_at(event)
        if index is None:
            return
        op_id, _, _, depth, _ = self._visible[index]
        on_arrow = self.canvasx(event.x) < (depth + 1) * self._step
        if op_id in self._branches and (depth == 0 or on_arrow):
            self._collapsed ^= {op_id}
        else:
            self._selected = op_id
        self._draw()
        self._highlight(event)

    def _leave(self, event):
        if self._hover is not None:
            self.itemconfigure(f"row{self._hover}", fill="")
            self._hover = None

    def _highlight(self, event):
        index = self._row_at(event)
        if index == self._hover:
            return
        self._leave(event)
        if index is not None and self._visible[index][0] != self._selected:
            self.itemconfigure(f"row{index}", fill="#dbe5e2")
            self._hover = index

    def _scroll(self, event):
        self.yview_scroll(-int(event.delta / 120), "units")
        self._highlight(event)
        return "break"
