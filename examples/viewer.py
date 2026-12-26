"""Run the drilled-cube viewport on Windows with python -m examples.viewer."""
from pathlib import Path
import tkinter as tk

from manifestcad import ParametricModel
from manifestcad.build123d_generator import Build123dGenerator
from manifestcad.tk_viewport import TkViewport


def create_window():
    model = ParametricModel.load(Path(__file__).with_name("demo_part.json"))
    result = Build123dGenerator().build(model.active_document())

    root = tk.Tk()
    root.title("ManifestCAD — Drilled cube")
    root.geometry("960x720")
    viewport = TkViewport(root)
    viewport.pack(fill=tk.BOTH, expand=True)
    root.update_idletasks()
    viewport.display(result)
    viewport.focus_set()
    return root, viewport


if __name__ == "__main__":
    window, viewport = create_window()
    window.mainloop()
