import math
import tkinter as tk
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from manifestcad.ui.radial.radial_menu import RadialMenu, hit_test


class HitTestTests(unittest.TestCase):
    def test_only_opted_in_commands_extend_beyond_the_second_ring(self):
        circle = Mock()
        circle.choices = {"Centred": Mock(), "Corner to corner": Mock()}
        groups = {"Shapes": {"Line": Mock(), "Circle": circle, "Square": None}}
        self.assertEqual(hit_test(190, 0, groups), ("Shapes", "Circle"))
        self.assertEqual(hit_test(285, 0, groups), ("Shapes", "Circle", "Corner to corner"))
        self.assertEqual(hit_test(286, 0, groups), (None, None))
        self.assertEqual(hit_test(200, -100, groups), (None, None))
        self.assertEqual(hit_test(200, 100, groups), (None, None))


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

    def open_shapes(self):
        self.line = Mock()
        self.circle, self.square = Mock(), Mock()
        for action in (self.circle, self.square):
            action.choices = {"Centred": Mock(), "Corner to corner": Mock()}
        self.commands = {"Shapes": {"Line": self.line, "Circle": self.circle, "Square": self.square},
                         "Sketch": {"Finish": Mock()}}
        self.menu.open(400, 400, None)

    def point(self, radius, degrees):
        angle = math.radians(degrees)
        return SimpleNamespace(x=self.menu._x + radius * self.menu._scale * math.cos(angle),
                               y=self.menu._y + radius * self.menu._scale * math.sin(angle))

    def labels(self):
        return {self.menu.itemcget(item, "text").replace("\n", " "): self.menu.itemcget(item, "fill")
                for item in self.menu.find_all() if self.menu.type(item) == "text"}

    def test_shapes_have_stable_directions_and_release_reuses_the_tool(self):
        for angle, label in ((-30, "Line"), (0, "Circle"), (30, "Square")):
            with self.subTest(label=label):
                self.open_shapes()
                event = self.point(145, angle)
                self.menu._drag(event)
                self.assertEqual(self.menu._active, ("Shapes", label))
                self.assertEqual("Centred" in self.labels(), label != "Line")
                self.menu._release(event)
                self.commands["Shapes"][label].assert_called_once_with()

    def test_dragging_above_and_below_each_shape_selects_its_own_mode(self):
        for label, angle in (("Circle", 0), ("Square", 30)):
            for mode, offset in (("Centred", -7.5), ("Corner to corner", 7.5)):
                with self.subTest(label=label, mode=mode):
                    self.open_shapes()
                    self.menu._drag(self.point(145, angle))
                    event = self.point(237, angle + offset)
                    self.menu._drag(event)
                    self.assertEqual(self.labels()[mode], "#062f33")
                    self.menu._release(event)
                    action = self.commands["Shapes"][label]
                    action.choices[mode].assert_called_once_with()
                    action.assert_not_called()
                    self.assertFalse(self.menu.active)

    def test_fast_release_can_reach_a_choice(self):
        self.open_shapes()
        self.menu._release(self.point(235, -8))
        self.circle.choices["Centred"].assert_called_once_with()

    def test_backtracking_from_a_choice_to_circle_reuses_last_mode(self):
        self.open_shapes()
        self.menu._drag(self.point(235, -8))
        self.menu._drag(self.point(145, 0))
        self.menu._release(self.point(145, 0))
        self.circle.assert_called_once_with()
        self.circle.choices["Centred"].assert_not_called()

    def test_backtracking_to_group_and_cancelling_close_choices(self):
        self.open_shapes()
        self.menu._drag(self.point(235, -8))
        self.menu._drag(self.point(70, 0))
        self.assertNotIn("Centred", self.labels())
        self.menu._drag(self.point(235, -8))
        self.menu.cancel()
        self.menu._release(self.point(235, -8))
        self.circle.choices["Centred"].assert_not_called()
        self.circle.assert_not_called()

    def test_disabled_choice_does_not_fall_back_to_parent(self):
        self.open_shapes()
        self.circle.choices["Centred"] = None
        event = self.point(237, -7)
        self.menu._drag(event)
        self.assertEqual(self.labels()["Centred"], "#a4afb6")
        self.menu._release(event)
        self.circle.assert_not_called()

    def test_dragging_past_the_menu_cancels(self):
        for radius, angle in ((191, -30), (191, -90), (286, -7), (0, 0)):
            with self.subTest(radius=radius, angle=angle):
                self.open_shapes()
                self.menu._drag(self.point(237, -7))
                self.menu._release(self.point(radius, angle))
                self.assertFalse(self.menu.active)
                self.line.assert_not_called()
                self.commands["Sketch"]["Finish"].assert_not_called()
                self.circle.assert_not_called()
                self.circle.choices["Centred"].assert_not_called()

    def test_disabled_offset_keeps_the_branch_open_without_highlighting(self):
        action = Mock()
        self.commands = {"Sketch": {"Coincident": action, "Offset": None}}
        self.menu.open(400, 400, None)
        event = SimpleNamespace(x=400 + 50 * self.menu._scale, y=400 - 130 * self.menu._scale)
        self.menu._drag(event)
        labels = self.labels()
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
