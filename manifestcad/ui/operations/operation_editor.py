"""Contextual editor for one existing operation in the current JSON document."""
import json
import tkinter as tk
from tkinter import ttk

from ...parametric_model import FileConflictError
from .. import theme


class OperationEditor(tk.Toplevel):
    """Keep uncommitted edits in the dialog until the entire part can regenerate."""

    def __init__(self, parent, operation, path, apply):
        super().__init__(parent)
        self.transient(parent)
        self.title(f"Edit {operation['name']}")
        self.configure(background=theme.PANEL)
        theme.dark_title_bar(self)
        self._operation_id = operation["id"]
        self._apply = apply
        self.name = tk.StringVar(self, value=operation["name"])
        self.enabled = tk.BooleanVar(self, value=operation["enabled"])
        self.error = tk.StringVar(self)
        self.minsize(400, 320)

        pane = ttk.Frame(self, padding=14)
        pane.pack(fill=tk.BOTH, expand=True)
        pane.columnconfigure(0, weight=1)
        pane.rowconfigure(3, weight=1)
        ttk.Label(pane, text=f"{operation['type']}   ·   {self._operation_id}").grid(
            row=0, column=0, sticky="w", pady=(0, 8)
        )
        ttk.Entry(pane, textvariable=self.name).grid(row=1, column=0, sticky="ew")
        ttk.Checkbutton(pane, text="Enabled", variable=self.enabled).grid(
            row=1, column=1, padx=(12, 0)
        )
        ttk.Label(pane, text="Parameters (JSON)").grid(row=2, column=0, sticky="w", pady=(12, 4))
        field = ttk.Frame(pane)
        field.grid(row=3, column=0, columnspan=2, sticky="nsew")
        self.parameters = tk.Text(
            field, width=54, height=16, font="TkFixedFont", undo=True, wrap="word",
            background=theme.CONTROL, foreground=theme.TEXT, insertbackground=theme.TEXT,
            selectbackground=theme.SELECTED, selectforeground=theme.TEXT,
            borderwidth=0, highlightthickness=1, highlightbackground=theme.BORDER,
            highlightcolor=theme.MINT, padx=8, pady=6,
        )
        scroll = ttk.Scrollbar(field, command=self.parameters.yview)
        self.parameters.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.parameters.pack(side="left", fill="both", expand=True)
        self.parameters.insert("1.0", json.dumps(operation["parameters"], indent=2, ensure_ascii=False))
        self.parameters.edit_reset()
        ttk.Label(pane, textvariable=self.error, foreground=theme.ERROR, wraplength=390).grid(
            row=4, column=0, columnspan=2, sticky="w", pady=4
        )
        ttk.Label(pane, text=f"Saves to {path.name}").grid(row=5, column=0, sticky="w")
        actions = ttk.Frame(pane)
        actions.grid(row=5, column=1, sticky="e")
        ttk.Button(actions, text="Cancel", command=self.destroy).pack(side="left", padx=6)
        ttk.Button(actions, text="Save & rebuild", command=self.save).pack(side="left")
        self.bind("<Escape>", lambda event: self.destroy())
        self.bind("<Control-Return>", lambda event: self.save())
        self.update_idletasks()
        self.geometry(f"+{parent.winfo_rootx() + 24}+{parent.winfo_rooty() + 32}")
        self.grab_set()
        self.parameters.focus_set()

    def save(self):
        try:
            self._apply(
                self._operation_id, name=self.name.get(), enabled=self.enabled.get(),
                parameters_json=self.parameters.get("1.0", "end-1c"),
            )
        except (OSError, ValueError, FileConflictError) as exc:
            self.error.set(str(exc))
            return
        self.destroy()
