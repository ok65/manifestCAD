"""A compact, JSON-backed operation tree drawn over the native viewport."""
import tkinter as tk
from tkinter import font

from .. import theme
from ..viewport.orientation_cube import CORNER_OFFSET
from ..window.transparent_overlay import make_transparent
from .hierarchy import operation_rows
from .icons import draw_icon


class OperationTree(tk.Canvas):
    """Present the document history without moving the camera or editing the model."""

    def __init__(self, parent, name, operations, cursor, *, viewport, on_seek):
        super().__init__(
            parent, background=theme.CANVAS, borderwidth=0, highlightthickness=0,
            takefocus=False,
        )
        # The background colour is a transparency key, close to the viewport for antialiasing.
        make_transparent(self)
        # A keyed window passes even clicks between letters to the viewport.
        # Give the tree first refusal over its rows, using Tk's normal event chain.
        viewport.bindtags((str(self), *viewport.bindtags()))
        self._viewport = viewport
        self._on_seek = on_seek
        self._seek_on_release = None
        self._pressed = False
        self._edit_on_release = False
        self._label = font.Font(root=self, family="Segoe UI", size=10)
        self._heading = font.Font(root=self, family="Segoe UI", size=10, weight="bold")
        self._step = self._label.metrics("linespace") + 10
        self._indent = round(self._step * 0.52)
        self._margin = self._step // 2
        self._collapsed = set()
        self._selected = None
        self.set_operations(name, operations, cursor)
        self.bind("<ButtonPress-1>", self._click)
        self.bind("<Double-ButtonPress-1>", lambda event: self._click(event, edit=True))
        self.bind("<B1-Motion>", self._drag)
        self.bind("<ButtonRelease-1>", self._release)
        self.bind("<Motion>", self._highlight)
        # Avoid picking geometry behind an operation label.
        self.bind("<ButtonPress-3>", self._context_menu)
        if viewport.menu:
            viewport.menu.bind_gesture(self)
        self.bind("<Leave>", self._leave)
        self.bind("<MouseWheel>", self._scroll)
        parent.bind("<Configure>", self._resize, add="+")

    @property
    def selected_id(self) -> str | None:
        """Identify the selected JSON operation even after regrouping or renaming."""
        return self._selected

    def set_operations(self, name, operations, cursor, *, reset=False):
        """Derive display rows from the complete history, including later features."""
        if reset:
            self._collapsed.clear()
            self._selected = None
            self.yview_moveto(0)
        self._rows = [(None, name, "part", 0, False)]
        # Sketches can appear below their consumer. Each jump still includes
        # exactly the operations through the target's original timeline index.
        self._positions = {None: 0}
        self._positions.update((op["id"], i) for i, op in enumerate(operations, 1))
        self._cursor = cursor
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
        if not any(row[0] == self._selected for row in self._rows):
            self._selected = None
        self._draw()

    def select_operation(self, op_id, *, collapse=False):
        """Highlight an operation and optionally fold its child sketch."""
        self._selected = op_id
        if collapse and op_id in self._branches:
            self._collapsed.add(op_id)
        if op_id is not None:
            self._collapsed.discard(None)
        self._draw()
        if op_id is None:
            return
        for i, (key, *_) in enumerate(self._visible):
            if key == op_id:
                y = i * self._step
                if y < self.canvasy(0) or y + self._step > self.canvasy(self.winfo_height()):
                    self.yview_moveto(i / len(self._visible))
                break

    def toggle(self, event=None):
        """Show or hide only the overlay, keeping its expansion state."""
        if self.winfo_manager():
            self._leave(event)
            self.place_forget()
        else:
            self.place(x=self._margin, y=self._margin)

    def _resize(self, event):
        if event.widget is self.master:
            self._size_to_content()

    def _size_to_content(self):
        # At small window sizes the scrollable history must leave the cube
        # visible and clickable below the File strip.
        space = self.master.winfo_height() - 2 * (self._margin + CORNER_OFFSET)
        height = min(self._step * len(self._visible), max(self._step, space))
        width = min(self._width, max(self._step, self.master.winfo_width() - 2 * self._margin))
        self.configure(width=width, height=height)

    def _normal_colour(self, index):
        op_id, _, _, _, inactive = self._visible[index]
        if inactive:
            return "#848b8c"
        return theme.MINT if op_id and op_id == self._selected else theme.TEXT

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
            face = self._heading if depth == 0 or op_id == self._selected else self._label
            self._width = max(self._width, depth * self._indent + 4 * self._step + face.measure(name))

        step = self._step
        # Find the latest active row by document order, not by screen position.
        latest = max((row[0] for row in self._visible if not row[4]), key=self._positions.get)
        last_top = max(
            (index for index, row in enumerate(self._visible) if row[3] == 1), default=0
        )
        guide = theme.MUTED
        if last_top:
            self.create_line(step / 2, step, step / 2, (last_top + 0.5) * step, fill=guide)
        for i, (op_id, name, kind, depth, inactive) in enumerate(self._visible):
            x, y = step / 2 + depth * self._indent, (i + 0.5) * step
            selected = op_id is not None and op_id == self._selected
            if selected:
                self.create_rectangle(x - step / 3, y - step / 2 + 1,
                                      self._width - step / 2, y + step / 2 - 1,
                                      fill=theme.SELECTED, outline="")
            if depth:
                start = y - step / 2 if depth == 2 else y
                end = x - step / 3 if op_id in self._branches else x + step / 4
                self.create_line(x - self._indent, start, x - self._indent, y, end, y, fill=guide)
            if op_id in self._branches:
                self._chevron(x, y, op_id in self._collapsed)
            colour = self._normal_colour(i)
            draw_icon(self, x + step * 0.75, y, step * 0.78, kind, colour)
            label = self.create_text(
                x + step * 1.35, y, anchor="w", text=name, tags=f"label{i}",
                fill=colour,
                font=self._heading if depth == 0 or selected else self._label,
            )
            if op_id == latest and (op_id is not None or (not self._cursor and len(self._rows) > 1)):
                left, _, right, bottom = self.bbox(label)
                self.create_line(left, bottom + 1, right, bottom + 1, width=2, fill=theme.MINT,
                                 tags="timeline")

        self.configure(scrollregion=(0, 0, self._width, len(self._visible) * step),
                       yscrollincrement=step)
        self._size_to_content()

    def _chevron(self, x, y, closed):
        d = self._step * 0.15
        if closed:
            points = (x-d/2, y-d, x+d/2, y, x-d/2, y+d)
        else:
            points = (x-d, y-d/2, x, y+d/2, x+d, y-d/2)
        self.create_line(*points, width=2, fill=theme.TEXT, capstyle=tk.ROUND, joinstyle=tk.ROUND)

    def _row_at(self, event):
        if not self.winfo_ismapped():
            return None
        x, y = event.x_root - self.winfo_rootx(), event.y_root - self.winfo_rooty()
        if not (0 <= x < self.winfo_width() and 0 <= y < self.winfo_height()):
            return None
        index = int(self.canvasy(y) // self._step)
        return index if 0 <= index < len(self._visible) else None

    def _context_menu(self, event):
        index = self._row_at(event)
        if index is None:
            return
        op_id, _, kind, depth, inactive = self._visible[index]
        if kind == "sketch" and not inactive and depth == 1:
            frame = self._viewport
            frame.select_profile(op_id)
            self.select_operation(op_id)
            frame.open_menu(event.x_root - frame.winfo_rootx(), event.y_root - frame.winfo_rooty(),
                            from_tree=True)
        return "break"

    def _history_arrow(self, index, target):
        """Draw a bent arrow beside the name, pointing along the timeline."""
        _, _, right, _ = self.bbox(f"label{index}")
        step = self._step
        x = min(right + 0.62 * step, self.winfo_width() - step / 2)
        y = (index + 0.5) * step
        d = step * 0.39
        forward = target > self._cursor
        self.create_oval(x-d, y-d, x+d, y+d, fill=theme.MINT if forward else theme.TEXT,
                         outline="", tags="history")
        a = d if forward else -d
        self.create_line(x+a*0.32, y+d*0.46, x-a*0.56, y+d*0.46, x-a*0.56, y-d*0.23,
                         x+a*0.05, y-d*0.23, x+a*0.69, y-d*0.23, smooth=True,
                         width=max(1.5, d*0.16), fill=theme.INK, arrow=tk.LAST,
                         arrowshape=(d*0.43, d*0.43, d*0.31), tags="history")

    def _over_history(self, event):
        bounds = self.bbox("history")
        if bounds:
            x = event.x_root - self.winfo_rootx()
            y = self.canvasy(event.y_root - self.winfo_rooty())
            return bounds[0] <= x <= bounds[2] and bounds[1] <= y <= bounds[3]
        return False

    def _click(self, event, *, edit=False):
        index = self._row_at(event)
        if index is None or event.state & 1:  # Shift-drag still pans.
            return
        self._pressed = True
        self._edit_on_release = False
        self._seek_on_release = None
        op_id, _, _, depth, _ = self._visible[index]
        if index == self._hover and self._over_history(event):
            self._seek_on_release = self._positions[op_id]
            return "break"
        on_arrow = event.x_root - self.winfo_rootx() < depth * self._indent + self._step * 0.84
        if op_id in self._branches and (depth == 0 or on_arrow):
            self._collapsed ^= {op_id}
        else:
            self._viewport.select_profile(op_id)
            self._selected = op_id
            self._edit_on_release = edit and op_id is not None
        self._draw()
        self._highlight(event)
        return "break"

    def _drag(self, event):
        if self._pressed:
            return "break"

    def _release(self, event):
        if self._pressed:
            self._pressed = False
            if self._seek_on_release is not None:
                target = self._seek_on_release
                self._seek_on_release = None
                if self._over_history(event):
                    self.after_idle(self._on_seek, target)
            elif self._edit_on_release:
                self._edit_on_release = False
                # Open the editor after Tk releases the viewport's pointer grab.
                self.event_generate("<<EditOperation>>", when="tail")
            return "break"

    def _leave(self, event):
        if self._hover is not None:
            self.delete("history")
            self.itemconfigure(f"label{self._hover}", fill=self._normal_colour(self._hover))
            self._hover = None

    def _highlight(self, event):
        if event.state & 0x0700:  # Keep camera gestures routed to the viewport.
            return
        index = self._row_at(event)
        if index != self._hover:
            self._leave(event)
            if index is not None:
                op_id, _, _, _, inactive = self._visible[index]
                if not inactive and op_id != self._selected:
                    self.itemconfigure(f"label{index}", fill=theme.MINT)
                target = self._positions[op_id]
                if target != self._cursor:
                    self._history_arrow(index, target)
                self._hover = index
        if index is not None:
            return "break"

    def _scroll(self, event):
        if self._row_at(event) is None:
            return
        self.yview_scroll(-int(event.delta / 120), "units")
        self._highlight(event)
        return "break"
