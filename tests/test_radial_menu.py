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

    def test_circle_tool_can_be_chosen_near_an_edge(self):
        activate = Mock()
        self.commands = {"Shapes": {"Circle": activate}}
        self.menu.open(1, 400, None)
        self.menu._release(SimpleNamespace(x=self.menu._x + 140 * self.menu._scale, y=400))
        activate.assert_called_once_with()
        self.assertFalse(self.menu.active)
