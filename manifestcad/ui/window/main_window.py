"""Host a JSON document, its feature tree and the generated viewport."""
from functools import partial
import tkinter as tk
from tkinter import messagebox

from ..operations.operation_editor import OperationEditor
from ..operations.operation_tree import OperationTree
from ..radial.commands import viewport_commands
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
        self.viewport.display(session.result)
        self.viewport.focus_set()

        # The full history drives the overlay. Only the active prefix builds the body.
        self.operation_tree = OperationTree(
            self, session.name, session.model.operations, session.model.cursor,
            viewport=self.viewport,
        )
        self.operation_tree.toggle()
        self.operation_tree.bind("<<EditOperation>>", self._open_editor)
        self.bind("<Key-t>", self.operation_tree.toggle)
        self.bind("<F5>", self._reload)

    def _refresh(self):
        self.title(f"ManifestCAD — {self.session.name}")
        model = self.session.model
        self.operation_tree.set_operations(self.session.name, model.operations, model.cursor)
        self.viewport.display(self.session.result, fit=False)

    def _open_editor(self, event):
        op_id = self.operation_tree.selected_id
        if op_id is not None:
            self._edit_by_id(op_id)

    def _edit_by_id(self, op_id):
        op = self.session.model.get_operation(op_id)
        OperationEditor(self, op, self.session.path, self._edit)

    def _commands(self, selection):
        units = self.session.model.metadata.get("units", "mm")
        return viewport_commands(self.viewport, selection, self.operation_tree,
                                 self._parallel_sketches, units)

    def _parallel_sketches(self, face):
        """Offer existing sketches by plane direction, without inferring face ownership."""
        normal = face.normal_at()
        choices = {}
        for op_id, profile in self.session.result.profiles.items():
            if abs(normal.dot(profile.plane.z_dir)) < 0.999999:
                continue
            name = self.session.model.get_operation(op_id)["name"]
            if name in choices or len(choices) == 3:
                # The tree can disambiguate duplicated names and browse long lists.
                return {}
            choices[name] = partial(self._edit_by_id, op_id)
        return choices

    def _edit(self, operation_id, **changes):
        self.session.edit(operation_id, **changes)
        self._refresh()

    def _reload(self, event):
        try:
            self.session.reload()
        except (ValueError, OSError) as exc:
            messagebox.showerror("Cannot reload model", str(exc), parent=self)
            return
        self._refresh()
