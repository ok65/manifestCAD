"""Coordinate and relation checks for the multi-pick sketch tools."""
from math import dist, sqrt
import unittest

from manifestcad.model_3d.sketches.drawing import centre_arc, make_entity, shape_lines


class DrawingToolsTests(unittest.TestCase):
    def test_arc_uses_start_radius_and_end_direction(self):
        arc = centre_arc((2, 3), (6, 3), (2, 13))
        self.assertEqual(arc["type"], "arc")
        self.assertEqual(arc["start"], [6, 3])
        self.assertEqual(arc["end"], [2, 7])
        self.assertAlmostEqual(arc["mid"][0], 2 + 2*sqrt(2))
        self.assertAlmostEqual(arc["mid"][1], 3 + 2*sqrt(2))

    def test_arc_sweeps_counterclockwise_past_the_halfway_point(self):
        arc = centre_arc((0, 0), (3, 4), (4, -3))
        self.assertEqual(arc["end"], [4, -3])
        self.assertAlmostEqual(dist(arc["mid"], (0, 0)), 5)
        self.assertLess(arc["mid"][0], 0)
        self.assertLess(arc["mid"][1], 0)

    def test_reject_undefined_arc_directions(self):
        for start, end in [((0, 0), (1, 2)), ((0, 1), (0, 0)), ((3, 4), (6, 8))]:
            with self.subTest(start=start, end=end), self.assertRaises(ValueError):
                centre_arc((0, 0), start, end)

    def check_loop(self, edges, links, base):
        for i, edge in enumerate(edges):
            following = (i+1) % len(edges)
            self.assertEqual(edge["type"], "line")
            self.assertEqual(edge["end"], edges[following]["start"])
            self.assertIn({"type": "coincident",
                           "refs": [[base+i, "end"], [base+following, "start"]]}, links)

    def test_rectangle_previews_match_persisted_sides_in_both_modes(self):
        for mode, centre, first, size in [
            ("corner", [1, 4], [3, 1], (4, 6)),
            ("centred", [3, 1], [7, -5], (8, 12)),
        ]:
            with self.subTest(mode=mode):
                preview = make_entity("rectangle", mode, (3, 1), (-1, 7))
                self.assertEqual(preview, {"type": "rectangle", "centre": centre,
                                           "width": size[0], "height": size[1]})
                edges, links = shape_lines("rectangle", mode, (3, 1), (-1, 7), base=5)
                self.assertEqual(len(edges), 4)
                self.check_loop(edges, links, 5)
                self.assertEqual(edges[0]["start"], first)
                self.assertEqual(edges[1]["end"], [-1, 7])
                for i in range(4):
                    self.assertIn({"type": "vertical" if i % 2 else "horizontal",
                                   "refs": [[5+i, "start"], [5+i, "end"]]}, links)
                self.assertNotIn("equal", [item["type"] for item in links])

    def test_squares_keep_equal_adjacent_sides(self):
        edges, links = shape_lines("square", "corner", (2, 3), (-1, 10), base=2)
        self.check_loop(edges, links, 2)
        self.assertEqual(edges[1]["end"], [-5, 10])
        self.assertIn({"type": "equal", "refs": [[2, "body"], [3, "body"]]}, links)

    def test_regular_polygons_use_the_first_vertex_and_close_exactly(self):
        for sides in (3, 5, 6, 11):
            with self.subTest(sides=sides):
                edges, links = shape_lines("polygon", "centred", (-1, 2), (2, 6), sides=sides, base=3)
                self.assertEqual(len(edges), sides)
                self.check_loop(edges, links, 3)
                self.assertEqual(edges[0]["start"], [2, 6])
                self.assertIn({"type": "regular", "refs": [[3+i, "body"] for i in range(sides)]}, links)
                length = dist(edges[0]["start"], edges[0]["end"])
                for edge in edges:
                    self.assertAlmostEqual(dist(edge["start"], (-1, 2)), 5)
                    self.assertAlmostEqual(dist(edge["start"], edge["end"]), length)

    def test_invalid_loops_cannot_be_placed(self):
        for sides in (2, 0, -1, 3.5):
            with self.subTest(sides=sides), self.assertRaises(ValueError):
                shape_lines("polygon", "centred", (0, 0), (3, 4), sides=sides)
        for tool, end in (("rectangle", (4, 0)), ("square", (0, 0)), ("polygon", (0, 0))):
            with self.subTest(tool=tool), self.assertRaises(ValueError):
                shape_lines(tool, "corner", (0, 0), end)
