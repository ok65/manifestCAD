"""Host the desktop viewport and manage its initial layout."""
import tkinter as tk

from ...model_3d import BuildResult
from ..operations.operation_tree import OperationTree
from ..viewport.tk_viewport import TkViewport


class MainWindow(tk.Tk):
    """The main ManifestCAD window."""

    def __init__(self, result: BuildResult, name: str, *, operations=(), cursor=0):
        super().__init__()
        self.title(f"ManifestCAD — {name}")
        self.geometry("960x720")
        self.viewport = TkViewport(self)
        self.viewport.pack(fill=tk.BOTH, expand=True)
        self.update_idletasks()
        self.viewport.display(result)
        self.viewport.focus_set()

        # A placed sibling sits over the native OCCT window without taking layout space.
        self.operation_tree = OperationTree(
            self, name, operations, cursor, viewport=self.viewport,
        )
        self.operation_tree.toggle()
        self.bind("<Key-t>", self.operation_tree.toggle)
