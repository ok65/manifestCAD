import tkinter as tk
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from manifestcad.ui.radial.radial_menu import RadialMenu


class RadialMenuTests(unittest.TestCase):
    def setUp(self):
        try:
            root = tk.Tk()
        except tk.TclError as error:
            self.skipTest(str(error))
        self.addCleanup(root.destroy)
        root.geometry("800x800")
        viewport = tk.Canvas(root)
        viewport.context = Mock()
        root.update_idletasks()
        self.commands = {}
        with patch("manifestcad.ui.radial.radial_menu.make_transparent"):
            self.menu = RadialMenu(viewport, lambda selection: self.commands)

    def test_disabled_offset_keeps_the_branch_open_without_highlighting(self):
        action = Mock()
        self.commands = {"Sketch": {"Coincident": action, "Offset": None}}
        self.menu.open(400, 400, None)
        event = SimpleNamespace(x=400 + 50 * self.menu._scale, y=400 - 130 * self.menu._scale)
        self.menu._drag(event)
        labels = {self.menu.itemcget(item, "text"): self.menu.itemcget(item, "fill")
                  for item in self.menu.find_all() if self.menu.type(item) == "text"}
        self.assertEqual(labels["Coincident"], "white")
        self.assertEqual(labels["Offset"], "#a4afb6")
        self.assertEqual(self.menu._active, ("Sketch", None))
        self.menu._release(event)
        action.assert_not_called()
        self.assertFalse(self.menu.active)

    def test_circle_receives_original_press_after_wheel_shifts_from_edge(self):
        presses = []
        self.commands = {"Shapes": {"Circle": lambda: presses.append(self.menu.press_point)}}
        self.menu.open(1, 400, None)
        self.menu._release(SimpleNamespace(x=self.menu._x + 140 * self.menu._scale, y=400))
        self.assertEqual(presses, [(1, 400)])
        self.assertFalse(self.menu.active)
