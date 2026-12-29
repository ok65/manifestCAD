"""Shared floating size entry for sketch dimensions and feature depth."""
import tkinter as tk

from ..theme import BORDER, CONTROL, INK, MINT, MUTED, PANEL, SELECTED, TEXT


class SizeBar(tk.Frame):
    """Keep editable controls on a native sibling of the transparent canvas."""

    def __init__(self, parent, value, apply, cancel, *, flip=None):
        super().__init__(parent, bg=PANEL, padx=6, pady=5, highlightthickness=1, highlightbackground=BORDER)
        self.title = tk.Label(self, bg=PANEL, fg=TEXT, font=("Segoe UI", 10, "bold"))
        self.title.pack(side="left", padx=(3, 8))
        self.entry = tk.Entry(self, textvariable=value, width=9, justify="right",
                              font=("Segoe UI", 11), relief="flat", highlightthickness=1,
                              bg=CONTROL, fg=TEXT, insertbackground=TEXT, highlightbackground=BORDER,
                              selectbackground=MINT, selectforeground=INK, highlightcolor=MINT)
        self.entry.pack(side="left", ipady=2)
        self.entry.bind("<ButtonRelease-1>", self._select_value)
        self.units = tk.Label(self, bg=PANEL, fg=MUTED)
        self.units.pack(side="left", padx=(1, 6))
        self.position = None
        for grip in (self, self.title, self.units):
            grip.configure(cursor="fleur")
            grip.bind("<ButtonPress-1>", self._grab_bar)
            grip.bind("<B1-Motion>", self._move_bar)
        buttons = [("Apply", apply, MINT), ("Cancel", cancel, CONTROL)]
        if flip:
            buttons.insert(0, ("Flip", flip, CONTROL))
        for text, action, colour in buttons:
            tk.Button(self, text=text, command=action, bg=colour, fg=INK if colour == MINT else TEXT,
                      activebackground=SELECTED, activeforeground=MINT,
                      font=("Segoe UI", 9), relief="flat", padx=7, cursor="hand2",
                      takefocus=False).pack(side="left", padx=2)

    def _select_value(self, event):
        # A click replaces the whole value. Preserve deliberate drag selections.
        if not self.entry.selection_present():
            self.entry.selection_range(0, tk.END)

    def _grab_bar(self, event):
        self._grab_offset = (event.x_root - self.winfo_rootx(),
                             event.y_root - self.winfo_rooty())

    def _move_bar(self, event):
        dx, dy = self._grab_offset
        self.position = (event.x_root - self.master.winfo_rootx() - dx,
                         event.y_root - self.master.winfo_rooty() - dy)
        self.event_generate("<<BarMoved>>")

    def show(self, width, height, left, top):
        left, top = self.position or (left, top)
        left = max(4, min(left, width - self.winfo_reqwidth() - 4))
        top = max(4, min(top, height - self.winfo_reqheight() - 4))
        self.place(x=round(left), y=round(top))
        self.lift()
        return left, top

    def hide(self):
        self.place_forget()
        self.position = None
