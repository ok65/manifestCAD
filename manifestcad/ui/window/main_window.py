"""Host a JSON document, its feature tree and the generated viewport."""
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from .. import theme
from ..config import Config
from ..operations.feature_mode import FeatureMode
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
        self.settings = Config()
        self.title(f"ManifestCAD — {session.name}")
        theme.configure(self)
        # The native Windows menu strip ignores Tk colours. Keep the viewport
        # and all its overlays together below a single charcoal File row.
        strip = tk.Frame(self, bg=theme.PANEL)
        strip.pack(fill=tk.X)
        file_button = tk.Menubutton(strip, text="File", underline=0, bg=theme.PANEL, fg=theme.TEXT,
                                   activebackground=theme.SELECTED, activeforeground=theme.MINT,
                                   borderwidth=0, padx=10, pady=3, font="TkMenuFont")
        file_button.pack(side=tk.LEFT)
        self.geometry(f"960x{720 + file_button.winfo_reqheight()}")
        self.file_menu = tk.Menu(file_button, tearoff=False)
        file_button.configure(menu=self.file_menu)
        workspace = tk.Frame(self, background=theme.CANVAS)
        workspace.pack(fill=tk.BOTH, expand=True)
        self.viewport = TkViewport(workspace, menu_commands=self._commands)
        self.viewport.pack(fill=tk.BOTH, expand=True)
        self.start_panel = ttk.Frame(workspace, padding=14)
        ttk.Label(self.start_panel, text="Start a sketch", font=("Segoe UI", 11, "bold")).pack(pady=(0, 8))
        for plane in ("XY", "XZ", "YZ"):
            button = ttk.Button(self.start_panel, text=plane, width=8,
                                command=lambda name=plane: self.sketch.create_sketch(plane=name))
            button.pack(side=tk.LEFT, padx=3)
        self.update_idletasks()
        self._display()
        self.viewport.focus_set()

        # The full history drives the overlay. Only the active prefix builds the body.
        self.operation_tree = OperationTree(
            workspace, session.name, session.model.operations, session.model.cursor,
            viewport=self.viewport, on_seek=self._seek,
        )
        self.operation_tree.toggle()
        self.sketch = SketchMode(workspace, self.viewport, session, self._refresh,
                                 self.operation_tree, self.settings)
        self.feature = FeatureMode(workspace, self.viewport, session, self._refresh, self.operation_tree)
        self._bind_file_commands()
        self.operation_tree.bind("<<EditOperation>>", self._open_editor)
        self.viewport.bind("<<SelectionChanged>>", self._selection_changed, add="+")
        self.viewport.bind("<F2>", self._parameters)
        self.bind("<Key-t>", self.operation_tree.toggle)
        self.bind("<F5>", self._reload)

    def _bind_file_commands(self):
        for label, key, action in (("New…", "n", self._new), ("Open…", "o", self._open)):
            self.file_menu.add_command(label=label, underline=0, accelerator=f"Ctrl+{key.upper()}", command=action)
            # Match before the sketch and viewport's single-key shortcuts (notably N).
            for widget in (self, self.viewport, self.sketch):
                widget.bind(f"<Control-{key}>", action)

    def _new(self, event=None):
        path = filedialog.asksaveasfilename(
            parent=self, title="New model", initialdir=self.session.path.parent,
            defaultextension=".json", filetypes=[("ManifestCAD model", "*.json")],
            confirmoverwrite=False,
        )
        if path:
            self._switch_model(Path(path), create=True)
        return "break"

    def _open(self, event=None):
        path = filedialog.askopenfilename(
            parent=self, title="Open model", initialdir=self.session.path.parent,
            filetypes=[("ManifestCAD model", "*.json"), ("All files", "*.*")],
        )
        if path:
            self._switch_model(Path(path))
        return "break"

    def _switch_model(self, path, *, create=False):
        if self.feature.active or self.sketch.has_draft:
            if not messagebox.askokcancel("Switch models", "Discard the unfinished operation and switch models?",
                                          parent=self, default=messagebox.CANCEL):
                return
        try:
            self.session.open(path, create=create)
        except FileExistsError:
            messagebox.showerror("Cannot create model", f"{path.name} already exists. Choose a new name.",
                                 parent=self)
            return
        except (ValueError, OSError, RuntimeError) as exc:
            messagebox.showerror("Cannot open model", str(exc), parent=self)
            return
        self.feature.cancel()
        self.sketch.finish(switching=True)
        frame = self.viewport
        frame.camera.stop()
        if not self.session.result.solid_id and not self.session.result.profiles:
            # A blank part has no bounds to fit after panning or zooming a previous one.
            frame.view.SetAt(0., 0., 0.)
            frame.view.Camera().SetScale(100.)
        frame.camera.isometric(animate=False)
        self._refresh(reset=True)
        frame.focus_set()

    def _display(self, *, fit=True):
        # Consumed sketches only show while editing. Free sketches remain visible.
        session = self.session
        visible = session.result.profiles.keys() - session.extruded_profiles
        self.viewport.display(session.result, fit=fit, visible_profiles=visible)
        if session.result.solid is None and not visible:
            self.start_panel.place(relx=0.5, rely=0.5, anchor="center")
        else:
            self.start_panel.place_forget()

    def _refresh(self, *, reset=False):
        self.title(f"ManifestCAD — {self.session.name}")
        model = self.session.model
        self.operation_tree.set_operations(self.session.name, model.operations, model.cursor, reset=reset)
        self._display(fit=reset)

    def _parameters(self, event):
        if self.feature.active:
            return
        op_id = self.sketch.operation_id or self.operation_tree.selected_id
        if op_id is not None:
            self.sketch.finish()
            self._edit_by_id(op_id)

    def _open_editor(self, event):
        if self.feature.active:
            return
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

    def _selection_changed(self, event):
        profile = self.viewport.selection.selected_profile
        if not self.sketch.active and (profile or self.operation_tree.selected_id in self.session.result.profiles):
            self.operation_tree.select_operation(profile)

    def _commands(self, selection):
        if self.feature.active:
            return {}
        if self.sketch.active:
            return self.sketch.commands()
        units = self.session.model.metadata.get("units", "mm")
        profile_id = selection.hovered_profile or selection.selected_profile or self.operation_tree.selected_id
        if profile_id not in self.session.available_profiles:
            profile_id = None
        return viewport_commands(self.viewport, selection, self.operation_tree,
                                 self.sketch.create_sketch, units,
                                 profile_id=profile_id, create_feature=self._create_feature)

    def _create_feature(self, profile_id, mode):
        try:
            self.feature.start(profile_id, mode)
        except ValueError as exc:
            messagebox.showerror("Cannot create feature", str(exc), parent=self)

    def _edit(self, operation_id, **changes):
        self.session.edit(operation_id, **changes)
        self._refresh()

    def _seek(self, cursor):
        if self.feature.active or self.sketch.has_draft:
            if not messagebox.askokcancel("Move in history", "Discard the unfinished operation and move in history?",
                                          parent=self, default=messagebox.CANCEL):
                return
        try:
            self.session.seek(cursor)
        except (ValueError, OSError, RuntimeError) as exc:
            messagebox.showerror("Cannot move in history", str(exc), parent=self)
            return
        self.feature.cancel()
        self.sketch.finish(switching=True)
        self.viewport.camera.stop()
        self.operation_tree.select_operation(None)
        self._refresh()

    def _reload(self, event):
        self.feature.cancel()
        self.sketch.finish()
        try:
            self.session.reload()
        except (ValueError, OSError) as exc:
            messagebox.showerror("Cannot reload model", str(exc), parent=self)
            return
        self._refresh()
