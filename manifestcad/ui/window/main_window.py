"""Host a JSON document, its feature tree and the generated viewport."""
import tkinter as tk
from tkinter import messagebox

from ..operations.operation_editor import OperationEditor
from ..operations.operation_tree import OperationTree
from ..radial.commands import viewport_commands
from ..sketches.sketch_mode import SketchMode
from ..viewport.tk_viewport import TkViewport
from .part_session import PartSession


class MainWindow(tk.Tk):
    """The main ManifestCAD window."""

    def __init__(self, session: PartSession):
        super().__init__()
        self.session = session
        self.title(f"ManifestCAD — {session.name}")
        self.geometry("960x720")
        self.viewport = TkViewport(self, menu_commands=self._commands)
        self.viewport.pack(fill=tk.BOTH, expand=True)
        self.update_idletasks()
        self._display()
        self.viewport.focus_set()

        # The full history drives the overlay. Only the active prefix builds the body.
        self.operation_tree = OperationTree(
            self, session.name, session.model.operations, session.model.cursor,
            viewport=self.viewport,
        )
        self.operation_tree.toggle()
        self.sketch = SketchMode(self, self.viewport, session, self._refresh, self.operation_tree)
        self.operation_tree.bind("<<EditOperation>>", self._open_editor)
        self.viewport.bind("<F2>", self._parameters)
        self.bind("<Key-t>", self.operation_tree.toggle)
        self.bind("<F5>", self._reload)

    def _display(self, *, fit=True):
        # Consumed sketches only show while editing. Free sketches remain visible.
        session = self.session
        used = {op["parameters"]["profile"] for op in session.model.active_document()["operations"]
                if op["enabled"] and op["type"] == "extrude"}
        visible = session.result.profiles.keys() - used
        self.viewport.display(session.result, fit=fit, visible_profiles=visible)

    def _refresh(self):
        self.title(f"ManifestCAD — {self.session.name}")
        model = self.session.model
        self.operation_tree.set_operations(self.session.name, model.operations, model.cursor)
        self._display(fit=False)

    def _parameters(self, event):
        op_id = self.sketch.operation_id or self.operation_tree.selected_id
        if op_id is not None:
            self.sketch.finish()
            self._edit_by_id(op_id)

    def _open_editor(self, event):
        op_id = self.operation_tree.selected_id
        if op_id is None or op_id == self.sketch.operation_id:
            return
        self.sketch.finish()
        if op_id in self.session.result.profiles:
            self.sketch.enter(op_id)
        else:
            self._edit_by_id(op_id)

    def _edit_by_id(self, op_id):
        op = self.session.model.get_operation(op_id)
        OperationEditor(self, op, self.session.path, self._edit)

    def _commands(self, selection):
        if self.sketch.active:
            return self.sketch.commands()
        units = self.session.model.metadata.get("units", "mm")
        return viewport_commands(self.viewport, selection, self.operation_tree,
                                 self.sketch.create_sketch, units)

    def _edit(self, operation_id, **changes):
        self.session.edit(operation_id, **changes)
        self._refresh()

    def _reload(self, event):
        self.sketch.finish()
        try:
            self.session.reload()
        except (ValueError, OSError) as exc:
            messagebox.showerror("Cannot reload model", str(exc), parent=self)
            return
        self._refresh()
